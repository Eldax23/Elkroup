import hashlib
import ipaddress
import logging
import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

logger = logging.getLogger(__name__)


def now():
    return time.time()


# the email in the request , it can be anything because it isn't validated yet
def sent_email(request):
    email = request.data.get('email' , '') if isinstance(request.data , dict) else ''
    return str(email).strip().lower()


# the network of the sender
# one ipv6 user can have a whole /64 network , so all its addresses are counted as one
def sender(request):
    address = BaseThrottle().get_ident(request) or ''
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    return str(ip.ipv4_mapped or ipaddress.ip_network((ip , 64) , strict=False))


# allows some requests every hour
# each request is counted before it runs , so sending many at the same time doesn't get around the limit
class HourlyThrottle(BaseThrottle):
    HOUR = 60 * 60
    limit = None
    key = None

    # who is being limited
    def get_subject(self , request):
        raise NotImplementedError

    def allow_request(self , request , view):
        # each hour has its own key , so a key can't expire while it's being counted
        subject = f'{int(now() // self.HOUR)}|{self.get_subject(request)}'
        # hashed because it can be very long or have characters that can't be in a key
        subject = hashlib.sha256(subject.encode('utf-8' , 'ignore')).hexdigest()
        key = f'throttle-{type(self).__name__}-{subject}'
        try:
            cache.add(key , 0 , self.HOUR * 2)
            self.key = key
            return cache.incr(key) <= self.limit
        except Exception:
            # logging in without limits is better than nobody being able to login
            logger.exception('could not count the request , is redis down?')
            return True

    # forget this request , for the ones that shouldn't be counted
    def give_back(self):
        if self.key is None:
            return
        key , self.key = self.key , None
        try:
            cache.decr(key)
        except Exception:
            logger.exception('could not give back the request , is redis down?')

    def wait(self):
        return self.HOUR - now() % self.HOUR


# the 3 limits below are only for the failed logins , the view gives back the others

# someone guessing the password of one account
# other senders have their own limit , so he can't lock the real owner out of his account
class SenderAccountLoginThrottle(HourlyThrottle):
    limit = 10

    def get_subject(self , request):
        return f'{sender(request)}|{sent_email(request)}'


# someone trying many accounts , it's higher because many people can share the same address
class SenderLoginThrottle(HourlyThrottle):
    limit = 100

    def get_subject(self , request):
        return sender(request)


# someone guessing the password of one account from many addresses
class AccountLoginThrottle(HourlyThrottle):
    limit = 100

    def get_subject(self , request):
        return sent_email(request)


class ResendVerificationThrottle(HourlyThrottle):
    limit = 3

    def get_subject(self , request):
        return request.user.pk


# the emails without an account are counted too , so it doesn't tell which ones exist
class SenderEmailResetThrottle(HourlyThrottle):
    limit = 3

    def get_subject(self , request):
        return f'{sender(request)}|{sent_email(request)}'


class SenderResetThrottle(HourlyThrottle):
    limit = 20

    def get_subject(self , request):
        return sender(request)


# so many senders can't fill the inbox of someone else
# the view skips the email without an error , because the owner didn't do anything wrong
class EmailResetThrottle(HourlyThrottle):
    limit = 10

    def get_subject(self , request):
        return sent_email(request)
