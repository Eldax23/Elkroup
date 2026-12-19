from django.db import migrations, models


# the constraint can't be added while there are duplicates , so keep only the first follow
def remove_duplicates(apps, schema_editor):
    Follow = apps.get_model('users', 'Follow')
    first_ids = Follow.objects.values('follower', 'following').annotate(first=models.Min('id')).values_list('first', flat=True)
    Follow.objects.exclude(pk__in=list(first_ids)).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0010_alter_user_profile_pic'),
    ]

    operations = [
        migrations.RunPython(remove_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='follow',
            constraint=models.UniqueConstraint(fields=('follower', 'following'), name='unique_follow'),
        ),
    ]
