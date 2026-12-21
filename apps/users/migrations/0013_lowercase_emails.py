from django.db import migrations
from django.db.models import Count
from django.db.models.functions import Lower


def lowercase_emails(apps , schema_editor):
    User = apps.get_model('users' , 'User')
    users = User.objects.annotate(lower_email=Lower('email'))

    # don't guess which account to keep
    repeated = users.values('lower_email').annotate(total=Count('pk')).filter(total__gt=1)
    if repeated:
        emails = ' , '.join(row['lower_email'] for row in repeated)
        raise RuntimeError(f'more than one account uses these emails , delete or change the extra ones first: {emails}')

    users.update(email=Lower('email'))


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0012_user_email_verified'),
    ]

    operations = [
        migrations.AlterModelManagers(
            name='user',
            managers=[
            ],
        ),
        migrations.RunPython(lowercase_emails , migrations.RunPython.noop),
    ]
