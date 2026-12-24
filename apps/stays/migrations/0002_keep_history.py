import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


# the pets move to a table that also keeps their names
def copy_pets(apps, schema_editor):
    BookedPet = apps.get_model('stays', 'BookedPet')
    old_rows = apps.get_model('stays', 'SittingRequest').pets.through.objects
    BookedPet.objects.bulk_create(
        BookedPet(sitting_request_id=row.sittingrequest_id, pet_id=row.pet_id, name=row.pet.name, species=row.pet.species)
        for row in old_rows.select_related('pet').order_by('pet_id')
    )


def copy_pets_back(apps, schema_editor):
    OldRow = apps.get_model('stays', 'SittingRequest').pets.through
    OldRow.objects.bulk_create(
        OldRow(sittingrequest_id=booked.sitting_request_id, pet_id=booked.pet_id)
        for booked in apps.get_model('stays', 'BookedPet').objects.exclude(pet=None)
    )


class Migration(migrations.Migration):

    dependencies = [
        ('pets', '0001_initial'),
        ('stays', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='BookedPet',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=50)),
                ('species', models.CharField(choices=[('cat', 'Cat'), ('dog', 'Dog'), ('bird', 'Bird'), ('rabbit', 'Rabbit'), ('hamster', 'Hamster'), ('fish', 'Fish'), ('turtle', 'Turtle'), ('other', 'Other')], max_length=10)),
                ('pet', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='bookings', to='pets.pet')),
                ('sitting_request', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='booked_pets', to='stays.sittingrequest')),
            ],
            options={
                'ordering': ('id',),
                'constraints': [models.UniqueConstraint(fields=('sitting_request', 'pet'), name='pet_booked_once_in_a_request')],
            },
        ),
        migrations.RunPython(copy_pets, copy_pets_back),
        migrations.RemoveField(model_name='sittingrequest', name='pets'),
        migrations.AddField(
            model_name='sittingrequest',
            name='pets',
            field=models.ManyToManyField(related_name='sitting_requests', through='stays.BookedPet', to='pets.pet'),
        ),
        migrations.AlterField(
            model_name='sittingrequest',
            name='owner',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='sent_sitting_requests', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterField(
            model_name='sittingrequest',
            name='sitter',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='received_sitting_requests', to=settings.AUTH_USER_MODEL),
        ),
    ]
