from django.db import transaction
from django.db.models.signals import post_delete , post_save , pre_save


# deletes the uploaded file of a model when it gets replaced , removed or its row gets deleted
# otherwise anyone who has the old link can still open it
def delete_unused_files(model , field):
    def delete(name):
        # wait until the change is actually saved
        storage = model._meta.get_field(field).storage
        transaction.on_commit(lambda: storage.delete(name))

    def before_save(instance , update_fields , **kwargs):
        instance._old_file = None
        if instance.pk and (update_fields is None or field in update_fields):
            instance._old_file = model.objects.filter(pk=instance.pk).values_list(field , flat=True).first()

    def after_save(instance , **kwargs):
        if instance._old_file and instance._old_file != getattr(instance , field).name:
            delete(instance._old_file)

    def after_delete(instance , **kwargs):
        if getattr(instance , field):
            delete(getattr(instance , field).name)

    pre_save.connect(before_save , sender=model , weak=False)
    post_save.connect(after_save , sender=model , weak=False)
    post_delete.connect(after_delete , sender=model , weak=False)
