from django.db import IntegrityError , transaction


# another request can change the database between validating and saving
# (taking the same username , deleting the pet of a new post ...)
# the database rejects it , so validate again to get the normal error instead of crashing
class ValidateAgainMixin:
    def save(self , **kwargs):
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError:
            self.run_validation(self.initial_data)
            raise
