def notification_context(request):
    """Context processor providing unread notifications count and recent notifications."""
    if request.user.is_authenticated:
        try:
            recent = list(request.user.notifications.all()[:10])
            if len(recent) < 10:
                unread_count = sum(1 for n in recent if not n.is_read)
            else:
                unread_count = request.user.notifications.filter(is_read=False).count()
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
