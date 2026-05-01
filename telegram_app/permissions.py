from telegram_app.models import Channel, Chat, ChatParticipant, Enrollment, Follow, Group


def is_chat_participant(user, chat: Chat) -> bool:
    return ChatParticipant.objects.filter(chat=chat, user=user).exists()


def is_group_member(user, group: Group) -> bool:
    if group.owner_id == user.id:
        return True
    return Enrollment.objects.filter(user=user, group=group, status="active").exists()


def is_group_admin(user, group: Group) -> bool:
    if group.owner_id == user.id:
        return True
    return Enrollment.objects.filter(user=user, group=group, status="active", role__in=["owner", "admin"]).exists()


def is_channel_follower(user, channel: Channel) -> bool:
    if channel.owner_id == user.id:
        return True
    return Follow.objects.filter(user=user, channel=channel).exists()


def is_channel_admin(user, channel: Channel) -> bool:
    if channel.owner_id == user.id:
        return True
    return Follow.objects.filter(user=user, channel=channel, role__in=["owner", "admin"]).exists()
