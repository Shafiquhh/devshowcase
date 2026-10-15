def notification_context(request):
    """Context processor providing unread notifications count and recent notifications."""
    if request.user.is_authenticated:
        try:
            unread_count = request.user.notifications.filter(is_read=False).count()
            recent = list(request.user.notifications.all()[:10])
            return {
                'unread_notifications_count': unread_count,
                'recent_notifications': recent,
            }
        except Exception:
            return {
                'unread_notifications_count': 0,
                'recent_notifications': [],
            }
    return {
        'unread_notifications_count': 0,
        'recent_notifications': [],
    }
