import io
import json
import os
import re
import tempfile
import time
import uuid
from datetime import datetime , timedelta
from unittest import mock , skipUnless
from urllib.parse import parse_qs , urlparse

from PIL import Image
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client , TransactionTestCase , override_settings
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient , APITestCase

from config.testing import location_exif , photo , run_together
from .emails import email_verification_token
from .models import User , Follow


class UserTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        self.bob = User.objects.create_user(username='bob' , email='bob@example.com' , password='StrongPass123!')
        self.client.force_authenticate(self.alice)

    def test_register_and_login_without_a_token(self):
        self.client.force_authenticate(None)
        data = {'username': 'carol' , 'email': 'carol@example.com' , 'password': 'StrongPass123!'}
        self.assertEqual(self.client.post('/api/auth/register/' , data).status_code , 201)
        self.assertEqual(self.client.post('/api/auth/login/' , data).status_code , 200)

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/users/myprofile/' , '/api/users/bob/' , '/api/users/?search=bob'):
            self.assertEqual(self.client.get(url).status_code , 401 , url)

    def test_email_is_only_visible_to_its_owner(self):
        self.assertEqual(self.client.get('/api/users/myprofile/').data['email'] , 'alice@example.com')
        self.assertNotIn('email' , self.client.get('/api/users/bob/').data)

    def test_email_verified_is_public_but_cant_be_changed(self):
        self.assertFalse(self.client.get('/api/users/bob/').data['email_verified'])
        self.client.patch('/api/users/myprofile/' , {'email_verified': True} , format='json')
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.email_verified)

    def test_patch_profile(self):
        res = self.client.patch('/api/users/myprofile/' , {'bio': 'hello' , 'email': 'new@example.com'})
        self.assertEqual(res.status_code , 200)
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.bio , 'hello')
        self.assertEqual(self.alice.email , 'alice@example.com')

    def test_location_is_removed_from_the_profile_picture(self):
        with tempfile.TemporaryDirectory() as folder , override_settings(MEDIA_ROOT=folder):
            image = photo('JPEG' , exif=location_exif())
            res = self.client.patch('/api/users/myprofile/' , {'profile_pic': image} , format='multipart')
            self.assertEqual(res.status_code , 200)
            self.alice.refresh_from_db()
            with Image.open(self.alice.profile_pic.path) as saved:
                self.assertEqual(dict(saved.getexif()) , {})

        # it can still be removed
        res = self.client.patch('/api/users/myprofile/' , {'profile_pic': None} , format='json')
        self.assertEqual((res.status_code , res.data['profile_pic']) , (200 , None))

    def test_users_added_from_the_admin_pages_can_login(self):
        User.objects.filter(pk=self.alice.pk).update(is_staff=True , is_superuser=True)
        # the admin pages use sessions instead of tokens
        client = Client()
        client.force_login(self.alice)
        for page in ('' , 'add/' , f'{self.bob.pk}/change/'):
            self.assertEqual(client.get(f'/admin/users/user/{page}').status_code , 200 , page)

        password = 'StrongPass123!'
        data = {'username': 'carol' , 'email': 'carol@example.com'}
        client.post('/admin/users/user/add/' , {**data , 'password': password , 'password1': password , 'password2': password})
        self.assertNotEqual(User.objects.get(username='carol').password , password)
        res = self.client.post('/api/auth/login/' , {'email': 'carol@example.com' , 'password': password})
        self.assertEqual(res.status_code , 200)

    def test_follow_info(self):
        self.assertEqual(self.client.post('/api/users/bob/follow/').data , {'following': True})
        Follow.objects.create(follower=self.bob , following=self.alice)

        profile = self.client.get('/api/users/bob/').data
        self.assertEqual((profile['followers_count'] , profile['following_count']) , (1 , 1))
        self.assertTrue(profile['is_following'])
        self.assertEqual(self.client.get('/api/users/myprofile/').data['followers_count'] , 1)

        self.assertEqual([u['username'] for u in self.client.get('/api/users/bob/followers/').data] , ['alice'])
        self.assertEqual([u['username'] for u in self.client.get('/api/users/bob/following/').data] , ['alice'])

        self.assertEqual(self.client.post('/api/users/bob/follow/').data , {'following': False})

    def test_cannot_follow_yourself(self):
        self.assertEqual(self.client.post('/api/users/alice/follow/').status_code , 400)

    def test_search(self):
        self.assertEqual([u['username'] for u in self.client.get('/api/users/?search=BO').data] , ['bob'])
        self.assertEqual(self.client.get('/api/users/').data , [])

    def test_null_characters_in_the_url_are_rejected(self):
        for url in ('/api/users/?search=%00' , '/api/users/bob%00/' , '/api/users/bob%00/posts/' , '/api/users/bob%00/followers/'):
            self.assertEqual(self.client.get(url).status_code , 400 , url)
        self.assertEqual(self.client.post('/api/users/bob%00/follow/').status_code , 400)


class DuplicateRequestTests(TransactionTestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        self.bob = User.objects.create_user(username='bob' , email='bob@example.com' , password='StrongPass123!')

    def test_registering_twice_at_the_same_time(self):
        data = {'username': 'carol' , 'email': 'carol@example.com' , 'password': 'StrongPass123!'}
        responses = run_together(lambda: APIClient().post('/api/auth/register/' , data))
        self.assertEqual(sorted(res.status_code for res in responses) , [201] + [400] * 7)
        failed = next(res for res in responses if res.status_code == 400)
        self.assertEqual(set(failed.data) , {'username' , 'email'})

    def test_taking_the_same_username_at_the_same_time(self):
        users = [self.alice , self.bob]

        def rename():
            client = APIClient()
            client.force_authenticate(users.pop())
            return client.patch('/api/users/myprofile/' , {'username': 'carol'}).status_code

        self.assertEqual(sorted(run_together(rename , times=2)) , [200 , 400])

    def test_following_many_times_at_the_same_time(self):
        def follow():
            client = APIClient()
            client.force_authenticate(self.alice)
            return client.post('/api/users/bob/follow/').data['following']

        # every request switches it , so half of them follow and the other half unfollow
        self.assertEqual(sorted(run_together(follow)) , [False] * 4 + [True] * 4)
        self.assertFalse(Follow.objects.exists())


class EmailVerificationTests(APITestCase):
    def setUp(self):
        # the limit of the resend endpoint is saved in the cache
        cache.clear()
        self.data = {'username': 'carol' , 'email': 'carol@example.com' , 'password': 'StrongPass123!'}

    def register(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post('/api/auth/register/' , self.data).status_code , 201)
        return User.objects.get(username='carol')

    # the uid and the token from the last email
    def link(self):
        query = parse_qs(urlparse(re.search(r'http\S+' , mail.outbox[-1].body).group()).query)
        return {'uid': query['uid'][0] , 'token': query['token'][0]}

    def verify(self , data):
        return self.client.post('/api/auth/verify-email/' , data)

    def test_register_sends_a_link(self):
        user = self.register()
        self.assertFalse(user.email_verified)
        self.assertEqual((len(mail.outbox) , mail.outbox[0].to) , (1 , ['carol@example.com']))
        self.assertTrue(mail.outbox[0].body.split('http')[1].startswith('://localhost:8000/verify-email?'))

        self.assertEqual(self.verify(self.link()).data , {'email_verified': True})
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        # it only works once
        self.assertEqual(self.verify(self.link()).status_code , 400)

    def test_link_opens_a_page(self):
        self.register()
        link = re.search(r'http\S+' , mail.outbox[0].body).group()
        self.assertContains(self.client.get(link.replace('http://localhost:8000' , '')) , 'Verify my email')

    def test_invalid_links(self):
        self.register()
        link = self.link()
        other = User.objects.create_user(username='dave' , email='dave@example.com' , password='StrongPass123!')
        for data in ({**link , 'token': link['token'][:-1] + 'x'} , {**link , 'uid': urlsafe_base64_encode(b'%d' % other.pk)}
                     , {**link , 'uid': 'not base64'} , {**link , 'uid': urlsafe_base64_encode(b'99999999999999999999')}
                     , {'uid': link['uid']} , {}):
            self.assertEqual(self.verify(data).status_code , 400 , data)
        self.assertFalse(User.objects.filter(email_verified=True).exists())

    def test_link_stops_working_when_the_email_changes(self):
        user = self.register()
        User.objects.filter(pk=user.pk).update(email='new@example.com')
        self.assertEqual(self.verify(self.link()).status_code , 400)

    def test_old_tokens_are_ignored(self):
        # the browser could still send the expired token of the last login
        self.client.credentials(HTTP_AUTHORIZATION='Bearer expired')
        self.register()
        self.assertEqual(self.verify(self.link()).status_code , 200)

    def test_link_expires(self):
        self.register()
        with mock.patch.object(email_verification_token , '_now' , return_value=datetime.now() + timedelta(days=4)):
            self.assertEqual(self.verify(self.link()).status_code , 400)

    def test_password_reset_tokens_are_not_accepted(self):
        user = self.register()
        token = default_token_generator.make_token(user)
        self.assertEqual(self.verify({**self.link() , 'token': token}).status_code , 400)

    @override_settings(EMAIL_BACKEND='config.emails.ReadableEmailBackend')
    def test_printed_link_can_be_copied(self):
        with mock.patch('sys.stdout' , io.StringIO()) as terminal:
            user = self.register()
        links = re.findall(r'http\S+' , terminal.getvalue())
        self.assertEqual(len(links) , 1)
        query = parse_qs(urlparse(links[0]).query)
        self.assertEqual(self.verify({'uid': query['uid'][0] , 'token': query['token'][0]}).status_code , 200)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    @override_settings(EMAIL_BACKEND='config.testing.BrokenEmailBackend')
    def test_registering_works_when_the_email_cant_be_sent(self):
        with self.assertLogs('apps.users.emails' , 'ERROR'):
            user = self.register()
        self.assertFalse(user.email_verified)

    def test_resend(self):
        user = self.register()
        first = self.link()
        self.client.force_authenticate(user)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post('/api/auth/verify-email/resend/').status_code , 200)
        self.assertEqual(len(mail.outbox) , 2)
        # both links work until one of them is used
        self.assertEqual(self.verify(first).status_code , 200)
        self.assertEqual(self.verify(self.link()).status_code , 400)
        # each request loads the user again , so it knows that he is verified now
        user.refresh_from_db()
        self.client.force_authenticate(user)
        self.assertEqual(self.client.post('/api/auth/verify-email/resend/').status_code , 400)

    def test_resend_is_limited(self):
        user = self.register()
        self.client.force_authenticate(user)
        statuses = [self.client.post('/api/auth/verify-email/resend/').status_code for _ in range(4)]
        self.assertEqual(statuses , [200 , 200 , 200 , 429])
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post('/api/auth/verify-email/resend/').status_code , 401)

    def test_one_account_for_each_inbox(self):
        self.register()
        for email in ('Carol@example.com' , 'CAROL@EXAMPLE.COM' , 'carol@Example.com'):
            res = self.client.post('/api/auth/register/' , {**self.data , 'username': 'other' , 'email': email})
            self.assertEqual((res.status_code , set(res.data)) , (400 , {'email'}) , email)

    def test_login_ignores_the_case_of_the_email(self):
        self.data['email'] = 'Carol@Example.com'
        self.assertEqual(self.register().email , 'carol@example.com')
        for email in ('carol@example.com' , 'Carol@Example.com' , 'CAROL@EXAMPLE.COM'):
            res = self.client.post('/api/auth/login/' , {'email': email , 'password': self.data['password']})
            self.assertEqual(res.status_code , 200 , email)

    def test_editing_the_profile_while_verifying(self):
        # loaded before the email gets verified , and saved after it
        user = self.register()
        self.assertEqual(self.verify(self.link()).status_code , 200)
        self.client.force_authenticate(user)
        self.assertEqual(self.client.patch('/api/users/myprofile/' , {'bio': 'hello'}).status_code , 200)
        user.refresh_from_db()
        self.assertEqual((user.bio , user.email_verified) , ('hello' , True))

    def test_username_is_not_in_the_email(self):
        self.data['username'] = 'www.evil.com'
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/api/auth/register/' , self.data)
        self.assertNotIn('evil.com' , mail.outbox[0].body)


class PasswordResetTests(APITestCase):
    URL = '/api/auth/password-reset/'
    NEW = 'AnotherPass456!'

    def setUp(self):
        # the limits are saved in the cache
        cache.clear()
        # each hour is counted alone , so the tests shouldn't start in one and end in the next
        patcher = mock.patch('apps.users.throttles.now' , return_value=time.time())
        self.now = patcher.start()
        self.addCleanup(patcher.stop)
        self.alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')

    def ask(self , email='alice@example.com' , **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.URL , {'email': email} , **kwargs)

    def link(self):
        query = parse_qs(urlparse(re.search(r'http\S+' , mail.outbox[-1].body).group()).query)
        return {'uid': query['uid'][0] , 'token': query['token'][0]}

    def confirm(self , password=NEW , **data):
        return self.client.post(f'{self.URL}confirm/' , {**self.link() , 'password': password , **data})

    def login(self , password , email='alice@example.com' , **kwargs):
        return self.client.post('/api/auth/login/' , {'email': email , 'password': password} , **kwargs)

    def test_reset(self):
        self.assertEqual(self.ask('Alice@Example.com').status_code , 200)
        self.assertEqual(mail.outbox[0].to , ['alice@example.com'])
        self.assertEqual(self.confirm().status_code , 200)
        self.assertEqual(self.login('StrongPass123!').status_code , 401)
        self.assertEqual(self.login(self.NEW).status_code , 200)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.email_verified)
        # it only works once
        self.assertEqual(self.confirm('ThirdPass789!').status_code , 400)

    def test_link_opens_a_page(self):
        self.ask()
        link = re.search(r'http\S+' , mail.outbox[0].body).group()
        self.assertContains(self.client.get(link.replace('http://localhost:8000' , '')) , 'Choose a new password')

    def test_same_answer_without_an_account(self):
        User.objects.create_user(username='banned' , email='banned@example.com' , password='StrongPass123!' , is_active=False)
        answer = self.ask()
        for email in ('ghost@example.com' , 'banned@example.com'):
            res = self.ask(email)
            self.assertEqual((res.status_code , res.data) , (answer.status_code , answer.data) , email)
        self.assertEqual(len(mail.outbox) , 1)
        self.assertEqual(self.ask('not an email').status_code , 400)

    def test_old_tokens_stop_working(self):
        old = self.login('StrongPass123!').data
        self.ask()
        self.confirm()
        self.assertEqual(self.client.post('/api/auth/refresh/' , {'refresh': old['refresh']}).status_code , 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old['access']}")
        self.assertEqual(self.client.get('/api/users/myprofile/').status_code , 401)

        new = self.login(self.NEW).data
        self.assertEqual(self.client.post('/api/auth/refresh/' , {'refresh': new['refresh']}).status_code , 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {new['access']}")
        self.assertEqual(self.client.get('/api/users/myprofile/').status_code , 200)

    def test_weak_passwords(self):
        self.ask()
        # the last one is similar to the email
        for password in ('123' , 'password' , '' , 'alice@example'):
            res = self.confirm(password)
            self.assertEqual((res.status_code , set(res.data)) , (400 , {'password'}) , password)
        self.assertEqual(self.confirm().status_code , 200)

    def test_the_current_password_cant_be_reused(self):
        self.ask()
        res = self.confirm('StrongPass123!')
        self.assertEqual((res.status_code , set(res.data)) , (400 , {'password'}))
        self.assertIn('already your password' , res.data['password'][0])
        # the link still works for another password
        self.assertEqual(self.confirm().status_code , 200)

    def test_the_current_password_is_only_told_with_a_valid_link(self):
        self.ask()
        res = self.confirm('StrongPass123!' , token='x-y')
        self.assertEqual((res.status_code , set(res.data)) , (400 , {'non_field_errors'}))

    def test_invalid_links(self):
        bob = User.objects.create_user(username='bob' , email='bob@example.com' , password='StrongPass123!')
        self.ask()
        verification = email_verification_token.make_token(self.alice)
        for data in ({'token': 'x-y'} , {'token': verification} , {'uid': 'x'} , {'uid': urlsafe_base64_encode(b'%d' % bob.pk)}):
            self.assertEqual(self.confirm(**data).status_code , 400 , data)
        # banned after asking for the link
        User.objects.filter(pk=self.alice.pk).update(is_active=False)
        self.assertEqual(self.confirm().status_code , 400)

    def test_link_expires(self):
        self.ask()
        with mock.patch.object(default_token_generator , '_now' , return_value=datetime.now() + timedelta(days=4)):
            self.assertEqual(self.confirm().status_code , 400)

    def test_disabled_passwords_stay_disabled(self):
        self.ask()
        self.alice.set_unusable_password()
        self.alice.save()
        self.assertEqual(self.ask().status_code , 200)
        self.assertEqual(len(mail.outbox) , 1)
        # a link that was made after disabling it
        token = default_token_generator.make_token(self.alice)
        self.assertEqual(self.confirm(token=token).status_code , 400)
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.has_usable_password())

    def test_asking_is_limited(self):
        # changing the case doesn't help
        emails = ('alice@example.com' , 'ALICE@example.com' , ' alice@example.com' , 'Alice@Example.com')
        self.assertEqual([self.ask(email).status_code for email in emails] , [200 , 200 , 200 , 429])
        self.assertEqual(self.ask('bob@example.com').status_code , 200)
        # the owner isn't blocked by someone else who used up his own limit
        self.assertEqual(self.ask(REMOTE_ADDR='10.0.0.1').status_code , 200)
        self.assertEqual(len(mail.outbox) , 4)

    def test_many_senders_cant_fill_an_inbox(self):
        statuses = {self.ask(REMOTE_ADDR=f'10.0.0.{i}').status_code for i in range(12)}
        self.assertEqual((statuses , len(mail.outbox)) , ({200} , 10))

    def test_failed_logins_are_limited(self):
        # a fake address in the header doesn't help
        for i in range(10):
            self.assertEqual(self.login('wrong' , HTTP_X_FORWARDED_FOR=f'10.0.0.{i}').status_code , 401)
        res = self.login('StrongPass123!' , HTTP_X_FORWARDED_FOR='10.0.0.99')
        self.assertEqual(res.status_code , 429)
        self.assertGreater(int(res['Retry-After']) , 0)
        # other accounts , and the real owner from another address , still work
        self.assertEqual(self.login('wrong' , email='bob@example.com').status_code , 401)
        self.assertEqual(self.login('StrongPass123!' , REMOTE_ADDR='10.0.0.1').status_code , 200)
        # it works again in the next hour
        self.now.return_value += 60 * 60
        self.assertEqual(self.login('StrongPass123!').status_code , 200)

    def test_trying_many_accounts_is_limited(self):
        with mock.patch('apps.users.throttles.SenderLoginThrottle.limit' , 3):
            statuses = [self.login('wrong' , email=f'user{i}@example.com').status_code for i in range(4)]
        self.assertEqual(statuses , [401 , 401 , 401 , 429])

    def test_guessing_from_many_addresses_is_limited(self):
        with mock.patch('apps.users.throttles.AccountLoginThrottle.limit' , 3):
            statuses = [self.login('wrong' , REMOTE_ADDR=f'10.0.0.{i}').status_code for i in range(4)]
        self.assertEqual(statuses , [401 , 401 , 401 , 429])

    def test_one_sender_cant_use_up_the_limit_of_the_account(self):
        with mock.patch('apps.users.throttles.AccountLoginThrottle.limit' , 15):
            for _ in range(30):
                self.login('wrong')
            self.assertEqual(self.login('StrongPass123!' , REMOTE_ADDR='10.0.0.1').status_code , 200)

    def test_addresses_of_the_same_ipv6_network_are_counted_together(self):
        for i in range(10):
            self.login('wrong' , REMOTE_ADDR=f'2001:db8:1:1::{i}')
        self.assertEqual(self.login('wrong' , REMOTE_ADDR='2001:db8:1:1:ffff::1').status_code , 429)
        self.assertEqual(self.login('wrong' , REMOTE_ADDR='2001:db8:1:2::1').status_code , 401)
        # these are ipv4 addresses , not one big network
        for i in range(12):
            self.assertEqual(self.login('wrong' , REMOTE_ADDR=f'::ffff:10.0.0.{i}').status_code , 401)

    def test_login_works_when_the_cache_is_down(self):
        with mock.patch('apps.users.throttles.cache.add' , side_effect=ConnectionError) , self.assertLogs('apps.users.throttles' , 'ERROR'):
            self.assertEqual(self.login('StrongPass123!').status_code , 200)
            self.assertEqual(self.login('wrong').status_code , 401)

    def test_normal_logins_are_not_limited(self):
        for _ in range(12):
            self.assertEqual(self.login('StrongPass123!').status_code , 200)

    def test_broken_login_requests(self):
        for data in ([] , 'x' , {'email': ['x'] , 'password': 'x'} , {'email': '\ud800' , 'password': 'x'}):
            res = self.client.post('/api/auth/login/' , json.dumps(data) , content_type='application/json')
            self.assertIn(res.status_code , (400 , 401) , data)


class SimultaneousLoginTests(TransactionTestCase):
    def test_guessing_many_passwords_at_the_same_time(self):
        # new ones each time , because redis keeps the old attempts
        email = f'{uuid.uuid4().hex}@example.com'
        address = f'2001:db8:{uuid.uuid4().hex[:4]}:{uuid.uuid4().hex[:4]}::1'
        User.objects.create_user(username='alice' , email=email , password='StrongPass123!')

        def guess():
            return APIClient().post('/api/auth/login/' , {'email': email , 'password': 'wrong'} , REMOTE_ADDR=address).status_code

        with mock.patch('apps.users.throttles.now' , return_value=time.time()):
            self.assertEqual(sorted(run_together(guess , times=25)) , [401] * 10 + [429] * 15)


# the same test but with the actual redis cache from settings.py
@skipUnless(os.getenv('TEST_REDIS') , 'TEST_REDIS is not set')
@override_settings(CACHES={'default': settings.REDIS_CACHE})
class RedisSimultaneousLoginTests(SimultaneousLoginTests):
    pass


class ApiDocsTests(APITestCase):
    def test_docs_are_open_to_everyone(self):
        for url in ('/api/docs/' , '/api/schema/'):
            self.assertEqual(self.client.get(url).status_code , 200 , url)

    # fails when a new endpoint can't be described automatically , or doesn't have a summary
    def test_every_endpoint_is_documented(self):
        with tempfile.NamedTemporaryFile() as file:
            call_command('spectacular' , '--validate' , '--fail-on-warn' , '--format' , 'openapi-json' , '--file' , file.name)
            paths = json.load(file)['paths']

        missing = [
            f'{method} {path}' for path , methods in paths.items()
            for method , details in methods.items() if not details.get('summary')
        ]
        self.assertEqual(missing , [])
        self.assertIn('/api/auth/login/' , paths)
