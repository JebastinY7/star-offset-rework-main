"""Dashboard overview: money is admin-only, and the "needs action" counts are right."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Shop, ShopOrder, ShopOrderItem, SpecialPriceEnquiry
from .vendor_models import Vendor, VendorJob

URL = "/api/dashboard/overview/"


class DashboardOverview(TestCase):
    def setUp(self):
        self.shop = Shop.objects.create(user=User.objects.create_user("shopper", password="x"), name="Shop A",
                                        owner_name="A", phone="9000000001", email="a@x.com")
        self.admin, self.staff, self.anon = APIClient(), APIClient(), APIClient()
        self.admin.force_authenticate(User.objects.create_superuser("boss", password="x"))
        self.staff.force_authenticate(User.objects.create_user("clerk", password="x", is_staff=True))

    def order(self, status, **kw):
        return ShopOrder.objects.create(shop=self.shop, status=status, total_amount=1000, **kw)

    def test_needs_login(self):
        self.assertIn(self.anon.get(URL).status_code, (401, 403))

    def test_action_counts(self):
        self.order("submitted")
        self.order("submitted")
        self.order("awaiting_payment")
        self.order("in_production")
        SpecialPriceEnquiry.objects.create(shop=self.shop, work_name="Cards", quantity=100)               # pending
        SpecialPriceEnquiry.objects.create(shop=self.shop, work_name="Flex", quantity=5, status="review")
        SpecialPriceEnquiry.objects.create(shop=self.shop, work_name="Old", quantity=5, status="quoted")  # not waiting on us
        a = self.admin.get(URL).data["actions"]
        self.assertEqual((a["new_orders"], a["awaiting_payment"], a["price_enquiries"]), (2, 1, 2))

    def test_staff_gets_no_money_and_no_enquiries(self):
        self.order("awaiting_payment")
        d = self.staff.get(URL).data
        self.assertFalse(d["is_admin"])
        self.assertIsNone(d["finance"])
        self.assertIsNone(d["actions"]["price_enquiries"])
        self.assertEqual(d["actions"]["awaiting_payment"], 1)

    def test_admin_gets_finance(self):
        self.order("payment_confirmed")
        d = self.admin.get(URL).data
        self.assertTrue(d["is_admin"])
        self.assertEqual(d["finance"]["revenue"], 1000.0)
        self.assertEqual(d["finance"]["outstanding"], 1000.0)   # payment_confirmed_at not set -> not collected


class DashboardCardsMatchTheList(TestCase):
    """Clicking a dashboard card opens /shop-orders with filters; the list total must equal the card's number."""

    def setUp(self):
        self.shop = Shop.objects.create(user=User.objects.create_user("shopper", password="x"), name="Shop A",
                                        owner_name="A", phone="9000000001", email="a@x.com")
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("boss", password="x"))
        today = timezone.localdate()
        past, future = today - timedelta(days=2), today + timedelta(days=5)
        self.o_new = self.order("submitted", delivery_date=past)              # open, late, unassigned
        self.o_pay = self.order("awaiting_payment", delivery_date=future)     # open, unassigned
        self.o_prod = self.order("in_production", delivery_date=past)         # open, late, assigned below
        self.o_ready = self.order("ready", delivery_date=future)
        self.o_done = self.order("completed", delivery_date=past)             # closed: never "delayed"
        self.o_cancel = self.order("cancelled", delivery_date=past)           # closed
        vendor = Vendor.objects.create(user=User.objects.create_user("vend", password="x"), name="V", owner_name="V",
                                       phone="9000000009", email="v@x.com")
        job = VendorJob.objects.create(order=self.o_prod, vendor=vendor, status="in_progress")
        job.items.set(self.o_prod.items.all())

    def order(self, status, **kw):
        o = ShopOrder.objects.create(shop=self.shop, status=status, total_amount=500, items_count=1, **kw)
        ShopOrderItem.objects.create(order=o, kind="normal", service_name="Cards", qty=10)
        return o

    def total(self, **params):
        return self.api.get("/api/admin/shop-orders/", params).data["total_count"]

    def test_every_card_matches_its_list(self):
        today = timezone.localdate().isoformat()
        stats = self.api.get(URL).data["stats"]
        period = {"date_from": today, "date_to": today}
        self.assertEqual(stats["total_orders"], self.total(hide_cancelled=1, **period))
        self.assertEqual(stats["completed"], self.total(status="completed", **period))
        self.assertEqual(stats["unassigned"], self.total(open=1, assign="none"))
        self.assertEqual(stats["in_production"], self.total(status="in_production"))
        self.assertEqual(stats["ready"], self.total(status="ready"))
        self.assertEqual(stats["delayed"], self.total(delayed=1))
        # and the numbers are what we built, not just equal to each other
        self.assertEqual((stats["total_orders"], stats["unassigned"], stats["delayed"]), (5, 3, 2))