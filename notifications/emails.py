from notifications.models import OutboxMessage

Kind = OutboxMessage.Kind

TEMPLATES = {
    Kind.REGISTRATION_CONFIRMED: ("You're in: {title}", "Your seat is confirmed."),
    Kind.REGISTRATION_WAITLISTED: (
        "Waitlisted: {title}",
        "The event is full, so you're on the waitlist. We'll email you if a seat opens.",
    ),
    Kind.WAITLIST_PROMOTED: (
        "A seat opened: {title}",
        "You've moved off the waitlist. Your seat is confirmed.",
    ),
    Kind.REGISTRATION_CANCELLED: ("Registration cancelled: {title}", "You cancelled your place."),
    Kind.EVENT_CANCELLED: ("Event cancelled: {title}", "The organizer cancelled this event."),
    Kind.EVENT_UPDATED: (
        "Event changed: {title}",
        "The organizer changed the time or place. The new details are below.",
    ),
}


def render(message: OutboxMessage) -> tuple[str, str]:
    subject, lead = TEMPLATES[message.kind]
    context = message.context
    # Titles come from users; a line break in a subject would make sending fail.
    subject = " ".join(subject.format(title=context["title"]).split())
    body = (
        f"{lead}\n\nEvent: {context['title']}\nStarts: {context['date_time']}\n"
        f"Location: {context['location']}\n"
    )
    return subject, body
