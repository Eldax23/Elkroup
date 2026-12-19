from django.db import migrations, models


# the default picture never existed , so users who still point to it have no picture
def clear_default_pic(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.filter(profile_pic='profiles/default.jpg').update(profile_pic=None)


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0009_remove_like_post_remove_like_user_remove_post_author_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='profile_pic',
            field=models.ImageField(blank=True, null=True, upload_to='profiles/'),
        ),
        migrations.RunPython(clear_default_pic, migrations.RunPython.noop),
    ]
