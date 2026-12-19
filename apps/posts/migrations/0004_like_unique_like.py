from django.conf import settings
from django.db import migrations, models


# the constraint can't be added while there are duplicates , so keep only the first like
def remove_duplicates(apps, schema_editor):
    Like = apps.get_model('posts', 'Like')
    first_ids = Like.objects.values('user', 'post').annotate(first=models.Min('id')).values_list('first', flat=True)
    Like.objects.exclude(pk__in=list(first_ids)).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('posts', '0003_comment_parent'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(remove_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='like',
            constraint=models.UniqueConstraint(fields=('user', 'post'), name='unique_like'),
        ),
    ]
