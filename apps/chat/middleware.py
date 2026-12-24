from channels.middleware import BaseMiddleware
from channels.db import database_sync_to_async
from django.db import close_old_connections
from django.contrib.auth.models import AnonymousUser
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import TokenError
from urllib.parse import parse_qs
import logging

logger = logging.getLogger(__name__)


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        # close any old db connections
        close_old_connections()

        # extract query params
        query_string = scope.get('query_string' , b'').decode()

        # parse it into dict
        params = parse_qs(query_string)

        # extract token
        token = params.get('token' , [None])[0]

        # if no token provided then the user will be treated as anonymous
        scope['user'] = AnonymousUser()

        if token:
            try:
                access_token = AccessToken(token)
                # the same checks as the api , so banned users and old passwords are rejected
                scope['user'] = await database_sync_to_async(JWTAuthentication().get_user)(access_token)
                # the consumer checks it again while the chat is open
                scope['access_token'] = access_token
                logger.info(f"JWT: Successfully authenticated user {scope['user'].pk}")
            except AuthenticationFailed as e:
                logger.warning(f"JWT rejected: {e}")
            except TokenError as e:
                logger.error(f"JWT TokenError: {e}")
            except Exception as e:
                logger.error(f"JWT Exception: {e}")



        return await super().__call__(scope, receive, send)
