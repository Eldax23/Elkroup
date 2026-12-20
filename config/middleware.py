from django.http import JsonResponse


# postgresql can't store or search for null characters , and they are never part of a valid url
# so reject them here instead of crashing in the query (the request body is checked by the serializers)
class RejectNullCharactersMiddleware:
    def __init__(self , get_response):
        self.get_response = get_response

    def __call__(self , request):
        # the path is already decoded , but the query string isn't
        if '\x00' in request.path or '%00' in request.META.get('QUERY_STRING' , ''):
            return JsonResponse({'detail': 'Null characters are not allowed.'} , status=400)

        return self.get_response(request)
