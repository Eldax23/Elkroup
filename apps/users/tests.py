import tempfile

from PIL import Image
from django.test import Client , TransactionTestCase , override_settings
from rest_framework.test import APIClient , APITestCase

from config.testing import location_exif , photo , run_together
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
