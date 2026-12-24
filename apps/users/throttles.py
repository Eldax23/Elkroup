import hashlib

from rest_framework.throttling import SimpleRateThrottle


# the email in the request , hashed because it can be anything (very long , has spaces ...)
def hash_email(request):
    email = request.data.get('email' , '') if isinstance(request.data , dict) else ''
    return hashlib.sha256(str(email).strip().lower().encode('utf-8' , 'ignore')).hexdigest()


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
