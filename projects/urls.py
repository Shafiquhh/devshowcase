from django.urls import path
from . import views

app_name = 'projects'

urlpatterns = [
    path('', views.home, name='home'),
    path('search/', views.search, name='search'),
    path('upload/', views.project_create, name='create'),
    path('project/<slug:slug>/', views.project_detail, name='detail'),
    path('project/<slug:slug>/edit/', views.project_edit, name='edit'),
    path('project/<slug:slug>/delete/', views.project_delete, name='delete'),
    path('project/<slug:slug>/like/', views.toggle_like, name='toggle_like'),
    path('image/<int:image_id>/delete/', views.delete_project_image, name='delete_image'),
    path('notifications/read-all/', views.mark_all_notifications_read, name='notifications_mark_all_read'),
    path('notifications/<int:pk>/read/', views.mark_notification_read, name='notification_read'),
]

