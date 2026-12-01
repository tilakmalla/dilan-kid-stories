targetScope = 'resourceGroup'

@description('Azure region for the Static Web App resource metadata.')
param location string = resourceGroup().location

@description('Deterministic Azure Static Web Apps resource name.')
param staticWebAppName string = 'dilan-stories'

@description('Deterministic Cosmos DB account name. Must remain globally unique.')
param cosmosAccountName string = 'dilan-stories-reactions'

resource staticWebApp 'Microsoft.Web/staticSites@2024-04-01' = {
  name: staticWebAppName
  location: location
  sku: {
    name: 'Free'
    tier: 'Free'
  }
  properties: {
    allowConfigFileUpdates: true
    stagingEnvironmentPolicy: 'Enabled'
  }
  tags: {
    project: 'dilan-stories'
    environment: 'web'
  }
}

resource cosmosAccount 'Microsoft.DocumentDB/databaseAccounts@2025-04-15' = {
  name: cosmosAccountName
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    enableFreeTier: true
    locations: [
      {
        locationName: location
        failoverPriority: 0
        isZoneRedundant: false
      }
    ]
    consistencyPolicy: {
      defaultConsistencyLevel: 'Session'
    }
    publicNetworkAccess: 'Enabled'
  }
  tags: {
    project: 'dilan-stories'
    environment: 'web'
  }
}

resource reactionsDatabase 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2025-04-15' = {
  parent: cosmosAccount
  name: 'dilan-stories'
  properties: {
    resource: {
      id: 'dilan-stories'
    }
    options: {
      throughput: 1000
    }
  }
}

resource reactionsContainer 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2025-04-15' = {
  parent: reactionsDatabase
  name: 'reactions'
  properties: {
    resource: {
      id: 'reactions'
      partitionKey: {
        paths: [
          '/storySlug'
        ]
        kind: 'Hash'
        version: 2
      }
      indexingPolicy: {
        automatic: false
        indexingMode: 'consistent'
      }
      defaultTtl: -1
    }
  }
}

resource staticWebAppSettings 'Microsoft.Web/staticSites/config@2024-04-01' = {
  parent: staticWebApp
  name: 'appsettings'
  properties: {
    COSMOS_CONNECTION_STRING: cosmosAccount.listConnectionStrings().connectionStrings[0].connectionString
    COSMOS_DATABASE: reactionsDatabase.name
    COSMOS_CONTAINER: reactionsContainer.name
  }
}

output SERVICE_WEB_NAME string = staticWebApp.name
output SERVICE_WEB_URI string = 'https://${staticWebApp.properties.defaultHostname}'
output SERVICE_WEB_RESOURCE_ID string = staticWebApp.id
output COSMOS_ACCOUNT_NAME string = cosmosAccount.name

