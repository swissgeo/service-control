from functools import lru_cache
from typing import TYPE_CHECKING, NewType

from boto3 import client
from pydantic import BaseModel

from django.conf import settings

from config.aws import config

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp import CognitoIdentityProviderClient


class CreateClientResponse(BaseModel):
    name: str
    client_id: str
    client_secret: str


class CognitoUser(BaseModel):
    username: str
    first_name: str
    last_name: str
    email: str
    org_name: str | None
    org_name_abbr: str | None
    org_unit_name: str | None
    org_uid: str | None


OrganizationGroup = NewType("OrganizationGroup", str)
UnitGroup = NewType("UnitGroup", str)


@lru_cache(maxsize=1)
def _get_client(endpoint_url: str) -> CognitoIdentityProviderClient:
    return client("cognito-idp", endpoint_url=endpoint_url, config=config)


class Client:
    """A low level client for managing cognito users and groups."""

    def __init__(self) -> None:
        self.endpoint_url = settings.COGNITO_ENDPOINT_URL
        self.user_pool_id = settings.COGNITO_POOL_ID
        self.client = _get_client(self.endpoint_url)

    def create_group(self, group: OrganizationGroup | UnitGroup) -> bool:
        """Create a new cognito user group.

        Returns False if the group already exists.
        """
        try:
            self.client.create_group(
                GroupName=group,
                UserPoolId=self.user_pool_id,
                Description="Managed by service-control",
            )
        except self.client.exceptions.GroupExistsException:
            return False
        return True

    def delete_group(self, group: OrganizationGroup | UnitGroup) -> bool:
        """Delete the cognito user group.

        Returns False id the group does not exist.
        """
        try:
            self.client.delete_group(GroupName=group, UserPoolId=self.user_pool_id)
        except self.client.exceptions.ResourceNotFoundException:
            return False
        return True

    def add_user_to_group(self, username: str, group: OrganizationGroup | UnitGroup) -> None:
        """Add a user to a cognito user group."""
        self.client.admin_add_user_to_group(
            UserPoolId=self.user_pool_id,
            Username=username,
            GroupName=group,
        )

    def remove_user_from_group(self, username: str, group: OrganizationGroup | UnitGroup) -> None:
        """Remove a user from a cognito user group."""
        self.client.admin_remove_user_from_group(
            UserPoolId=self.user_pool_id,
            Username=username,
            GroupName=group,
        )

    def create_app_client(self, name: str, token_duration_mins: int | None) -> CreateClientResponse:
        """Create cognito app client"""
        if not token_duration_mins:
            token_duration_mins = int(settings.DEFAULT_M2M_TOKEN_DURATION_MINS)
        resp = self.client.create_user_pool_client(
            UserPoolId=self.user_pool_id,
            ClientName=name,
            GenerateSecret=True,
            AccessTokenValidity=token_duration_mins,
            TokenValidityUnits={"AccessToken": "minutes"},
            AllowedOAuthFlowsUserPoolClient=True,
            AllowedOAuthFlows=["client_credentials"],
            ExplicitAuthFlows=["ALLOW_REFRESH_TOKEN_AUTH"],
            AllowedOAuthScopes=[settings.DEFAULT_M2M_SCOPE],
        )
        return CreateClientResponse(
            name=resp["UserPoolClient"]["ClientName"],
            client_id=resp["UserPoolClient"]["ClientId"],
            client_secret=resp["UserPoolClient"]["ClientSecret"],
        )

    def delete_app_client(self, client_id: str) -> bool:
        """Delete cognito app client"""
        try:
            self.client.delete_user_pool_client(
                UserPoolId=self.user_pool_id,
                ClientId=client_id,
            )
        except self.client.exceptions.ResourceNotFoundException:
            return False
        return True

    def update_user_roles(self, username: str, roles: list[str]) -> None:
        """Update the roles of a user in user pool"""
        self.client.admin_update_user_attributes(
            UserPoolId=self.user_pool_id,
            Username=username,
            UserAttributes=[{"Name": "custom:roles", "Value": ",".join(roles)}],
        )
