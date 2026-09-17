"""Include Notification Fabric router coverage in the primary CI discovery suite."""

from tests.test_notification_router import NotificationRouterTests

__all__ = ["NotificationRouterTests"]
