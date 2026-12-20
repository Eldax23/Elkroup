import io
import os
import tempfile
from unittest import mock

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError , transaction
from django.test import TransactionTestCase , override_settings
from rest_framework.test import APIClient , APITestCase

from apps.pets.models import Pet
from apps.users.models import User , Follow
from config.testing import location_exif , photo , run_together
from .models import Post , Comment , Like


class PostTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        self.bob = User.objects.create_user(username='bob' , email='bob@example.com' , password='StrongPass123!')
        self.post = Post.objects.create(author=self.bob , content='hello')
        self.url = f'/api/posts/{self.post.pk}/'
        self.client.force_authenticate(self.alice)

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/feed/' , '/api/discover/' , '/api/posts/' , self.url):
            self.assertEqual(self.client.get(url).status_code , 401 , url)

    def test_get_post(self):
        data = self.client.get(self.url).data
        self.assertIn('created_at' , data)
        self.assertNotIn('email' , data['author'])
        self.assertFalse(data['is_owner'])

    def test_only_the_author_can_change_a_post(self):
        self.assertEqual(self.client.patch(self.url , {'content': 'x'}).status_code , 403)
        self.assertEqual(self.client.delete(self.url).status_code , 403)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(self.url , {'content': 'x'}).data['content'] , 'x')
        self.assertEqual(self.client.delete(self.url).status_code , 204)

    def test_create_post_with_image(self):
        file = io.BytesIO()
        Image.new('RGB' , (2 , 2)).save(file , 'PNG')
        image = SimpleUploadedFile('pic.png' , file.getvalue() , 'image/png')
        with tempfile.TemporaryDirectory() as folder , override_settings(MEDIA_ROOT=folder):
            res = self.client.post('/api/posts/' , {'content': 'pic' , 'image': image} , format='multipart')
        self.assertEqual(res.status_code , 201)
        self.assertEqual(res.data['likes_count'] , 0)
        self.assertIn('/media/posts_pics/' , res.data['image'])

    def test_location_is_removed_from_images(self):
        with tempfile.TemporaryDirectory() as folder , override_settings(MEDIA_ROOT=folder):
            image = photo('JPEG' , exif=location_exif())
            pk = self.client.post('/api/posts/' , {'content': 'pic' , 'image': image} , format='multipart').data['id']
            with Image.open(Post.objects.get(pk=pk).image.path) as saved:
                self.assertEqual(dict(saved.getexif()) , {})

            # the same when changing it later
            image = photo('JPEG' , exif=location_exif())
            self.assertEqual(self.client.patch(f'/api/posts/{pk}/' , {'image': image} , format='multipart').status_code , 200)
            with Image.open(Post.objects.get(pk=pk).image.path) as saved:
                self.assertEqual(dict(saved.getexif()) , {})

    def test_posts_about_a_pet(self):
        mine = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        other = Pet.objects.create(owner=self.bob , name='Rex' , species='dog')
        data = self.client.post('/api/posts/' , {'content': 'nap time' , 'pet_id': mine.pk}).data
        self.assertEqual(data['pet'] , {'id': mine.pk , 'name': 'Mishmish' , 'species': 'cat'})

        for pet in (other.pk , 9999):
            self.assertEqual(self.client.post('/api/posts/' , {'content': 'x' , 'pet_id': pet}).status_code , 400)
            self.assertEqual(self.client.patch(f"/api/posts/{data['id']}/" , {'pet_id': pet}).status_code , 400)

        posts = self.client.get(f'/api/pets/{mine.pk}/posts/').data['results']
        self.assertEqual([post['id'] for post in posts] , [data['id']])
        self.assertEqual(self.client.get('/api/pets/9999/posts/').status_code , 404)

        # the old posts can still be edited after the pet gets another owner
        Pet.objects.filter(pk=mine.pk).update(owner=self.bob)
        res = self.client.patch(f"/api/posts/{data['id']}/" , {'content': 'edited' , 'pet_id': mine.pk})
        self.assertEqual((res.status_code , res.data['pet']['id']) , (200 , mine.pk))

        # and they stay after the pet is deleted
        mine.delete()
        self.assertIsNone(self.client.get(f"/api/posts/{data['id']}/").data['pet'])

    def test_remove_the_pet_from_a_post(self):
        pet = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        post = Post.objects.create(author=self.alice , content='x' , pet=pet)
        res = self.client.patch(f'/api/posts/{post.pk}/' , {'pet_id': None} , format='json')
        self.assertEqual((res.status_code , res.data['pet']) , (200 , None))

    def test_feed_only_has_followed_users(self):
        self.assertEqual(self.client.get('/api/feed/').data['results'] , [])
        Follow.objects.create(follower=self.alice , following=self.bob)
        self.assertEqual(len(self.client.get('/api/feed/').data['results']) , 1)

    def test_posts_are_fetched_in_one_query(self):
        for i in range(5):
            post = Post.objects.create(author=self.bob , content=str(i))
            Like.objects.create(user=self.alice , post=post)
        with self.assertNumQueries(1):
            self.client.get('/api/discover/')

    def test_like_toggle(self):
        Comment.objects.create(post=self.post , author=self.bob , content='1')
        Comment.objects.create(post=self.post , author=self.bob , content='2')
        self.assertEqual(self.client.post(self.url + 'like/').data , {'liked': True , 'likes_count': 1})
        data = self.client.get(self.url).data
        self.assertEqual((data['likes_count'] , data['comments_count'] , data['is_liked']) , (1 , 2 , True))
        self.assertEqual(self.client.post(self.url + 'like/').data , {'liked': False , 'likes_count': 0})

    def test_duplicate_likes_are_rejected(self):
        Like.objects.create(user=self.alice , post=self.post)
        with self.assertRaises(IntegrityError) , transaction.atomic():
            Like.objects.create(user=self.alice , post=self.post)

    def test_only_the_author_can_change_a_comment(self):
        comment = Comment.objects.create(post=self.post , author=self.bob , content='mine')
        url = f'/api/comments/{comment.pk}/'
        self.assertEqual(self.client.patch(url , {'content': 'x'}).status_code , 403)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(url , {'content': 'x'}).status_code , 200)

    def test_replies(self):
        url = self.url + 'comments/'
        top = self.client.post(url , {'content': 'top'}).data['id']
        reply = self.client.post(url , {'content': 'reply' , 'parent': top}).data
        self.assertEqual(reply['parent'] , top)
        # replying to a reply goes under the same top-level comment
        nested = self.client.post(url , {'content': 'nested' , 'parent': reply['id']}).data
        self.assertEqual(nested['parent'] , top)

        with self.assertNumQueries(2):
            comments = self.client.get(url).data
        self.assertEqual([r['content'] for r in comments[0]['replies']] , ['reply' , 'nested'])

        other = Post.objects.create(author=self.bob , content='other')
        res = self.client.post(f'/api/posts/{other.pk}/comments/' , {'content': 'x' , 'parent': top})
        self.assertEqual(res.status_code , 400)

    def test_comment_parent_cannot_be_changed(self):
        first = Comment.objects.create(post=self.post , author=self.alice , content='1')
        second = Comment.objects.create(post=self.post , author=self.alice , content='2')
        self.client.patch(f'/api/comments/{second.pk}/' , {'parent': first.pk})
        second.refresh_from_db()
        self.assertIsNone(second.parent)


class DuplicateRequestTests(TransactionTestCase):
    def test_liking_many_times_at_the_same_time(self):
        alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        post = Post.objects.create(author=alice , content='hello')

        def like():
            client = APIClient()
            client.force_authenticate(alice)
            return client.post(f'/api/posts/{post.pk}/like/').data['liked']

        # every request switches it , so half of them like and the other half unlike
        self.assertEqual(sorted(run_together(like)) , [False] * 4 + [True] * 4)
        self.assertFalse(Like.objects.exists())

    def test_the_pet_is_deleted_before_saving_the_post(self):
        alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        pet = Pet.objects.create(owner=alice , name='Mishmish' , species='cat')
        client = APIClient()
        client.force_authenticate(alice)

        # deleted by another request right after the validation
        def delete_pet(serializer , value):
            Pet.objects.filter(pk=value.pk).delete()
            return value

        with mock.patch('apps.posts.serializers.WritePostMixin.validate_pet_id' , delete_pet):
            res = client.post('/api/posts/' , {'content': 'x' , 'pet_id': pet.pk})
        self.assertEqual((res.status_code , set(res.data)) , (400 , {'pet_id'}))
        self.assertFalse(Post.objects.exists())


# the files are only deleted after the transaction ends , which doesn't happen in a normal TestCase
class DeletedFilesTests(TransactionTestCase):
    def test_old_images_are_deleted(self):
        alice = User.objects.create_user(username='alice' , email='alice@example.com' , password='StrongPass123!')
        client = APIClient()
        client.force_authenticate(alice)

        with tempfile.TemporaryDirectory() as folder , override_settings(MEDIA_ROOT=folder):
            def files():
                return [name for _ , _ , names in os.walk(folder) for name in names]

            pk = client.post('/api/posts/' , {'content': 'x' , 'image': photo()} , format='multipart').data['id']
            first = files()
            client.patch(f'/api/posts/{pk}/' , {'content': 'same image'})
            self.assertEqual(files() , first)
            client.patch(f'/api/posts/{pk}/' , {'image': photo()} , format='multipart')
            self.assertEqual(len(files()) , 1)
            self.assertNotEqual(files() , first)
            client.delete(f'/api/posts/{pk}/')
            self.assertEqual(files() , [])

            for _ in range(2):
                client.patch('/api/users/myprofile/' , {'profile_pic': photo()} , format='multipart')
                self.assertEqual(len(files()) , 1)
            client.patch('/api/users/myprofile/' , {'profile_pic': None} , format='json')
            self.assertEqual(files() , [])

            # deleting the account deletes everything that was uploaded
            client.post('/api/posts/' , {'content': 'x' , 'image': photo()} , format='multipart')
            client.patch('/api/users/myprofile/' , {'profile_pic': photo()} , format='multipart')
            self.assertEqual(len(files()) , 2)
            User.objects.get(pk=alice.pk).delete()
            self.assertEqual(files() , [])
