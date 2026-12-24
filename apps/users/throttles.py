import hashlib

from rest_framework.throttling import SimpleRateThrottle


# the email in the request , hashed because it can be anything (very long , has spaces ...)
def hash_email(request):
    email = request.data.get('email' , '') if isinstance(request.data , dict) else ''
    return hashlib.sha256(str(email).strip().lower().encode('utf-8' , 'ignore')).hexdigest()


# only counts the failed attempts , so logging in normally is never limited
class FailedLoginThrottle(SimpleRateThrottle):
    def throttle_success(self):
        return True

    # called by the view after a failed attempt
    def count_failure(self):
        # read again , because other attempts could have failed in the meantime
        self.cache.set(self.key , [self.now , *self.cache.get(self.key , [])] , self.duration)


# someone guessing the password of one account
# the address is included , so he can't lock the real owner out of his account
class AccountLoginThrottle(FailedLoginThrottle):
    scope = 'login-account'
    rate = '10/hour'

    def get_cache_key(self , request , view):
        return self.cache_format % {'scope': self.scope , 'ident': f'{self.get_ident(request)}-{hash_email(request)}'}


# someone trying many accounts , it's higher because many people can share the same address
class AddressLoginThrottle(FailedLoginThrottle):
    scope = 'login-address'
    rate = '100/hour'

    def get_cache_key(self , request , view):
        return self.cache_format % {'scope': self.scope , 'ident': self.get_ident(request)}


# so nobody can fill the inbox of someone else
# it counts the emails without an account too , so it doesn't tell which ones exist
class PasswordResetEmailThrottle(SimpleRateThrottle):
    scope = 'password-reset-email'
    rate = '3/hour'

    def get_cache_key(self , request , view):
        return self.cache_format % {'scope': self.scope , 'ident': hash_email(request)}


class PasswordResetAddressThrottle(SimpleRateThrottle):
    scope = 'password-reset-address'
    rate = '20/hour'

    def get_cache_key(self , request , view):
        return self.cache_format % {'scope': self.scope , 'ident': self.get_ident(request)}
