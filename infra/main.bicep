// Procedure Intelligence backend. Deploy from the Azure portal as a Global Administrator: the template also grants the
// app its SharePoint permission, and Entra ID refuses that for anyone else.
extension microsoftGraphV1

@description('Short name used in every resource name.')
@minLength(3)
@maxLength(12)
param appName string = 'procintel'

param location string = resourceGroup().location

@description('SharePoint site that holds the Procedures library and the lists.')
@minLength(20)
param siteUrl string

param modelName string = 'gpt-5-mini'
param modelVersion string = '2025-08-07'

@description('Thousand tokens per minute.')
@minValue(10)
param modelCapacity int = 100

@description('Scan the whole Procedures library every hour.')
param hourlyScan bool = false

@description('Leave as is: the newest install is the one the SharePoint site uses.')
param installedAt string = utcNow('yyyy-MM-ddTHH:mm:ssZ')

var release = loadJsonContent('release.json')

@description('Code package of this release.')
param packageUri string = 'https://github.com/${loadJsonContent('release.json').repo}/releases/download/${loadJsonContent('release.json').tag}/app.zip'

var site = endsWith(siteUrl, '/') ? substring(siteUrl, 0, length(siteUrl) - 1) : siteUrl
var allowedOrigin = 'https://${split(site, '/')[2]}'
var suffix = take(uniqueString(resourceGroup().id), 6)
var funcName = 'func-${appName}-${suffix}'
var aoaiName = 'aoai-${appName}-${suffix}'
var deployContainer = 'app-package'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'st${appName}${suffix}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }

  resource blobs 'blobServices' = {
    name: 'default'
    resource container 'containers' = { name: deployContainer }
  }
}

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${appName}-${suffix}'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
}

resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-${appName}-${suffix}'
  location: location
  kind: 'web'
  properties: { Application_Type: 'web', WorkspaceResourceId: law.id, DisableLocalAuth: true }
}

resource aoai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: aoaiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: aoaiName
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aoai
  name: modelName
  sku: { name: 'GlobalStandard', capacity: modelCapacity }
  properties: { model: { format: 'OpenAI', name: modelName, version: modelVersion } }
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: 'plan-${appName}-${suffix}'
  location: location
  kind: 'functionapp'
  sku: { tier: 'FlexConsumption', name: 'FC1' }
  properties: { reserved: true }
}

resource func 'Microsoft.Web/sites@2024-04-01' = {
  name: funcName
  location: location
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${deployContainer}'
          authentication: { type: 'SystemAssignedIdentity' }
        }
      }
      scaleAndConcurrency: { maximumInstanceCount: 40, instanceMemoryMB: 2048 }
      runtime: { name: 'python', version: '3.11' }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      cors: { allowedOrigins: [ allowedOrigin ], supportCredentials: false }
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appi.properties.ConnectionString }
        { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'Authorization=AAD' }
        { name: 'SHAREPOINT_SITE_URL', value: site }
        { name: 'AZURE_OPENAI_ENDPOINT', value: aoai.properties.endpoint }
        { name: 'AZURE_OPENAI_DEPLOYMENT', value: model.name }
        { name: 'HOURLY_SCAN', value: string(hourlyScan) }
        { name: 'FUNCTION_APP_RESOURCE_ID', value: resourceId('Microsoft.Web/sites', funcName) }
        { name: 'INSTALLED_AT', value: installedAt }
        { name: 'TEMPLATE_VERSION', value: release.tag }
      ]
    }
  }
  dependsOn: [ storage::blobs::container ]
}

func roleId(id string) string => subscriptionResourceId('Microsoft.Authorization/roleDefinitions', id)

var storageRoles = [
  'b7e6dc6d-f1e8-4753-8033-0f276bb0955b' // Storage Blob Data Owner
  '974c5e8b-45b9-4653-ba55-5f855dd0fb88' // Storage Queue Data Contributor
  '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3' // Storage Table Data Contributor
]
resource storageAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for id in storageRoles: {
  scope: storage
  name: guid(storage.id, funcName, id)
  properties: { principalId: func.identity.principalId, principalType: 'ServicePrincipal', roleDefinitionId: roleId(id) }
}]

resource logAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: appi
  name: guid(appi.id, funcName, 'metrics')
  properties: {
    principalId: func.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: roleId('3913510d-42f4-4e42-8a64-420c390055eb') // Monitoring Metrics Publisher
  }
}

resource aiAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: aoai
  name: guid(aoai.id, funcName, 'openai')
  properties: {
    principalId: func.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: roleId('5e0bd9bd-7b93-4f28-af87-19fc36ad61bd') // Cognitive Services OpenAI User
  }
}

// The app reads its own function key, to write it into the App Configuration list. Nothing else is allowed.
resource keyReader 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, funcName, 'key-reader')
  properties: {
    roleName: '${funcName} key reader'
    description: 'Lets the Procedure Intelligence app read its own function key.'
    type: 'CustomRole'
    assignableScopes: [ resourceGroup().id ]
    permissions: [ { actions: [ 'Microsoft.Web/sites/host/listkeys/action' ], notActions: [] } ]
  }
}

resource selfAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: func
  name: guid(func.id, 'self')
  properties: {
    principalId: func.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: keyReader.id
  }
}

// SharePoint read and write (Sites.ReadWrite.All), the only Microsoft Graph permission the code uses.
resource graph 'Microsoft.Graph/servicePrincipals@v1.0' existing = {
  appId: '00000003-0000-0000-c000-000000000000'
}

resource sharePointAccess 'Microsoft.Graph/appRoleAssignedTo@v1.0' = {
  appRoleId: '9492366f-7969-46a4-8d15-ed1a20078fff'
  principalId: func.identity.principalId
  resourceId: graph.id
}

// Last, so the app's first sign-in already carries the SharePoint permission (Azure caches that sign-in for hours).
resource code 'Microsoft.Web/sites/extensions@2024-04-01' = {
  parent: func
  name: 'onedeploy'
  properties: { packageUri: packageUri, remoteBuild: false }
  dependsOn: [ storageAccess, logAccess, aiAccess, selfAccess, sharePointAccess ]
}

output whatHappensNext string = 'Nothing else to run. Within about 15 minutes the app tests itself and fills in plantAi, AIExtract and azureSetup in ${site}/Lists/AppConfiguration'
output apiBaseUrl string = 'https://${func.properties.defaultHostName}/api'
output setupCheckUrl string = 'https://${func.properties.defaultHostName}/api/setup/check'
output functionAppName string = func.name
output functionAppResourceId string = func.id
output grantTo string = func.identity.principalId
output keyLocation string = 'Azure portal > ${funcName} > App keys > default'
output templateVersion string = release.tag
