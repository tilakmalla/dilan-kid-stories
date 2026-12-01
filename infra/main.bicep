targetScope = 'subscription'

@description('Resource group created for Dilan Stories.')
param resourceGroupName string = 'dilan-stories-rg'

@description('Azure region used for the resource group and application resources.')
param location string = 'centralus'

resource applicationGroup 'Microsoft.Resources/resourceGroups@2024-11-01' = {
  name: resourceGroupName
  location: location
  tags: {
    project: 'dilan-stories'
    environment: 'web'
  }
}

module application 'resources.bicep' = {
  name: 'dilan-stories-resources'
  scope: applicationGroup
  params: {
    location: location
  }
}

output RESOURCE_GROUP_NAME string = applicationGroup.name
output SERVICE_WEB_NAME string = application.outputs.SERVICE_WEB_NAME
output SERVICE_WEB_URI string = application.outputs.SERVICE_WEB_URI
output SERVICE_WEB_RESOURCE_ID string = application.outputs.SERVICE_WEB_RESOURCE_ID
output COSMOS_ACCOUNT_NAME string = application.outputs.COSMOS_ACCOUNT_NAME
