"""Customers page directory: staff can read it, nobody can change anything through it, private fields stay private."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Shop, ShopOrder
from .vendor_models import Vendor, VendorJob


class Directory(TestCase):
    def setUp(self):
        self.shop = Shop.objects.create(user=User.objects.create_user("shop1", password="x"), name="Alpha Prints",
                                        owner_name="Anil", phone="9000000001", email="a@x.com",
                                        notes="PRIVATE NOTE", gst_number="33ABCDE1234F1Z5")
        self.idle = Shop.objects.create(user=User.objects.create_user("shop2", password="x", is_active=False),
                                        name="Beta Press", owner_name="Bala", phone="9000000002", email="b@x.com")
        ShopOrder.objects.create(shop=self.shop, total_amount=100)
        ShopOrder.objects.create(shop=self.shop, total_amount=200)
        self.vendor = Vendor.objects.create(user=User.objects.create_user("vend1", password="x"), name="Flex Works",
                                            owner_name="Vel", phone="9000000011", email="v@x.com", notes="PRIVATE VENDOR NOTE")
        VendorJob.objects.create(order=ShopOrder.objects.first(), vendor=self.vendor, status="in_progress")
        VendorJob.objects.create(order=ShopOrder.objects.first(), vendor=self.vendor, status="completed")

        self.staff, self.admin, self.shopper, self.anon = APIClient(), APIClient(), APIClient(), APIClient()
        self.staff.force_authenticate(User.objects.create_user("clerk", password="x", is_staff=True))
        self.admin.force_authenticate(User.objects.create_superuser("boss", password="x"))
        self.shopper.force_authenticate(self.shop.user)

    def test_staff_can_read_shops_with_order_counts(self):
        r = self.staff.get("/api/directory/shops/")
        self.assertEqual(r.status_code, 200)
        rows = {s["name"]: s for s in r.data["results"]}
        self.assertEqual(rows["Alpha Prints"]["orders"], 2)
        self.assertIsNotNone(rows["Alpha Prints"]["last_order"])
        self.assertEqual((rows["Beta Press"]["orders"], rows["Beta Press"]["last_order"]), (0, None))
        self.assertEqual(r.data["stats"], {"total": 2, "active": 1, "inactive": 1, "new_this_month": 2})

    def test_private_fields_are_not_exposed(self):
        body = str(self.staff.get("/api/directory/shops/").data) + str(self.staff.get("/api/directory/vendors/").data)
        for secret in ("PRIVATE NOTE", "PRIVATE VENDOR NOTE", "33ABCDE1234F1Z5"):
            self.assertNotIn(secret, body)

    def test_filters(self):
        names = lambda **p: [s["name"] for s in self.staff.get("/api/directory/shops/", p).data["results"]]
        self.assertEqual(names(q="beta"), ["Beta Press"])
        self.assertEqual(names(q="9000000001"), ["Alpha Prints"])
        self.assertEqual(names(status="inactive"), ["Beta Press"])
        self.assertEqual(names(status="active"), ["Alpha Prints"])
        self.assertEqual(names(account="disabled"), [])

    def test_vendors_open_jobs_only_count_live_work(self):
        d = self.staff.get("/api/directory/vendors/").data
        self.assertEqual(d["results"][0]["open_jobs"], 1)          # the completed job is not "open"
        self.assertEqual(d["stats"], {"total": 1, "active": 1, "inactive": 0, "open_jobs": 1})

    def test_read_only_and_not_for_shops_or_visitors(self):
        for url in ("/api/directory/shops/", "/api/directory/vendors/"):
            self.assertIn(self.anon.get(url).status_code, (401, 403))
            self.assertEqual(self.shopper.get(url).status_code, 403)       # a shop / vendor login is not staff
            self.assertEqual(self.staff.post(url, {"name": "x"}, format="json").status_code, 405)
            self.assertEqual(self.admin.get(url).status_code, 200)