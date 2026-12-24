import csv

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.http import HttpResponse

from .models import AccessToken, Annotation, Lamning, LamningWikipediaLink, Comment, Feedback, CustomTag, KMRLamningType, UserDetails

def tsv_response(filename, header, rows):
    """Return a TSV file download"""
    response = HttpResponse(content_type='text/tab-separated-values; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    writer = csv.writer(response, dialect='excel-tab')
    writer.writerow(header)
    writer.writerows(rows)
    return response

class LamningAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'created_time', 'changed_time']
    list_filter = ['created_time', 'changed_time', 'user']
    search_fields = ['description', 'title']

class CommentAdmin(admin.ModelAdmin):
    list_display = ['content', 'user', 'created_time']
    list_filter = ['created_time', 'user']
    search_fields = ['content']

class LamningWikipediaLinkAdmin(admin.ModelAdmin):
    list_display = ['kmr_lamning', 'wikipedia', 'created_time']
    list_filter = ['kmr_lamning', 'wikipedia']
    search_fields = ['kmr_lamning', 'wikipedia']

class AnnotationAdmin(admin.ModelAdmin):
    list_display = ['title', 'target_type', 'author_name_string', 'publisher', 'created_time']
    list_filter = ['target_type', 'author_name_string', 'publisher']
    search_fields = ['title', 'author_name_string', 'subject']
    list_per_page = 500

class KMRLamningTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'raa_id', 'slug']
    list_filter = ['raa_id']
    search_fields = ['name', 'description', 'protection_description', 'other_comments']
    autocomplete_fields = ['related_tags']

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('related_tags')

    @admin.display(description='Relaterade taggar')
    def related_tag_list(self, obj):
        return ', '.join(t.name for t in obj.related_tags.all())

class CustomTagAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'created_time']
    list_filter = ['created_time']
    search_fields = ['name', 'description']
    actions = ['export_as_tsv']

    @admin.action(description='Exportera valda taggar som TSV', permissions=['view'])
    def export_as_tsv(self, request, queryset):
        return tsv_response(
            'tags.tsv',
            ['id', 'name', 'slug', 'description', 'wikipedia', 'created_time', 'changed_time'],
            ([
                tag.pk,
                tag.name,
                tag.slug,
                tag.description,
                tag.wikipedia,
                tag.created_time.isoformat(),
                tag.changed_time.isoformat(),
            ] for tag in queryset),
        )

class FeedbackAdmin(admin.ModelAdmin):
    list_display = ['user', 'created_time']
    list_filter = ['user']
    search_fields = ['message']

class AccessTokenAdmin(admin.ModelAdmin):
    list_display = ['user', 'created_time']
    list_filter = ['user']
    search_fields = ['token']

class UserDetailsAdmin(admin.ModelAdmin):
    list_display = ['user', 'profile_privacy']
    list_filter = ['profile_privacy']
    search_fields = ['user']

class AccountAdmin(UserAdmin):
    actions = ['export_as_tsv']

    @admin.action(description='Exportera valda konton som TSV', permissions=['view'])
    def export_as_tsv(self, request, queryset):
        return tsv_response(
            'accounts.tsv',
            ['id', 'username', 'display_name', 'email', 'is_active', 'is_staff', 'date_joined', 'last_login'],
            ([
                user.pk,
                user.username,
                user.first_name,
                user.email,
                user.is_active,
                user.is_staff,
                user.date_joined.isoformat(),
                user.last_login.isoformat() if user.last_login else '',
            ] for user in queryset),
        )

# replace Django's default user admin
admin.site.unregister(User)
admin.site.register(User, AccountAdmin)
admin.site.register(Lamning, LamningAdmin)
admin.site.register(LamningWikipediaLink, LamningWikipediaLinkAdmin)
admin.site.register(Annotation, AnnotationAdmin)
admin.site.register(Comment, CommentAdmin)
admin.site.register(Feedback, FeedbackAdmin)
admin.site.register(CustomTag, CustomTagAdmin)
admin.site.register(KMRLamningType, KMRLamningTypeAdmin)
admin.site.register(AccessToken, AccessTokenAdmin)
admin.site.register(UserDetails, UserDetailsAdmin)
