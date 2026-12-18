"""Reports > Shop Performance / Vendor Performance / Work Analysis: admin only, and the totals tie to the landing page."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Shop, ShopOrder, ShopOrderExpense, ShopOrderItem
from .vendor_models import Vendor, VendorJob

HOME = "/api/reports/home/"


def url(kind):
    return f"/api/reports/analysis/{kind}/"


class Analysis(TestCase):
    def setUp(self):
        self.admin, self.staff, self.anon = APIClient(), APIClient(), APIClient()
        self.admin.force_authenticate(User.objects.create_superuser("boss", password="x"))
        self.staff.force_authenticate(User.objects.create_user("clerk", password="x", is_staff=True))
        self.a = self.shop("A", "9000000001")
        self.b = self.shop("B", "9000000002")
        self.v1 = self.vendor("V1", "9000000011")
        self.v2 = self.vendor("V2", "9000000012")

        # order 1 (shop A): Cards 400 + Flex 600 = 1000, paid; V1 does both for 300
        self.o1 = self.order(self.a, 1000, paid=True, status="completed")
        self.cards = self.item(self.o1, "Cards", 100, 400)
        self.flex = self.item(self.o1, "Flex", 2, 600)
        self.job(self.o1, self.v1, 300, "completed", [self.cards, self.flex])
        # order 2 (shop A): Cards only, 500 estimate but final price 700, not paid; V2 does it for 200 (still open)
        self.o2 = self.order(self.a, 500, final=700)
        self.item(self.o2, "Cards", 50, 500)
        self.job(self.o2, self.v2, 200, "in_progress", self.o2.items.all())
        # order 3 (shop B): no estimate on the line, not assigned
        self.o3 = self.order(self.b, 250)
        self.item(self.o3, "Banner", 1, None)
        # a cancelled order and a quote-only job never count
        self.order(self.b, 9999, status="cancelled")
        self.job(self.o3, self.v1, 111, "quoted", [])

    def shop(self, name, phone):
        return Shop.objects.create(user=User.objects.create_user(name.lower(), password="x"), name=f"Shop {name}",
                                   owner_name=name, phone=phone, email=f"{name.lower()}@x.com")

    def vendor(self, name, phone):
        return Vendor.objects.create(user=User.objects.create_user(name.lower(), password="x"), name=name,
                                     owner_name=name, phone=phone, email=f"{name.lower()}@x.com")

    def order(self, shop, total, final=None, paid=False, status="submitted"):
        return ShopOrder.objects.create(shop=shop, status=status, total_amount=total, final_amount=final,
                                        payment_confirmed_at=timezone.now() if paid else None)

    def item(self, order, name, qty, estimate):
        return ShopOrderItem.objects.create(order=order, kind="normal", service_name=name, qty=qty, estimate=estimate)

    def job(self, order, vendor, price, status, items):
        j = VendorJob.objects.create(order=order, vendor=vendor, status=status, vendor_price=price)
        j.items.set(items)
        return j

    def get(self, kind, **params):
        return self.admin.get(url(kind), params)

    # ---- access
    def test_admin_only(self):
        for kind in ("shops", "vendors", "work"):
            self.assertIn(self.anon.get(url(kind)).status_code, (401, 403))
            self.assertEqual(self.staff.get(url(kind)).status_code, 403)
            self.assertEqual(self.staff.get(url(kind) + "export/").status_code, 403)

    def test_unknown_kind(self):
        self.assertEqual(self.get("nope").status_code, 404)

    # ---- totals tie to the landing page KPIs
    def test_shop_totals_match_landing_page(self):
        home = self.admin.get(HOME).data["summary"]
        s = self.get("shops").data["summary"]
        self.assertEqual((s["orders"], s["revenue"], s["collected"], s["vendor_cost"], s["gross_profit"]),
                         (home["orders"], home["revenue"], home["collections"], home["vendor_cost"], home["gross_profit"]))
        self.assertEqual(s["shops"], home["shops"])

    def test_shop_rows(self):
        rows = {r["name"]: r for r in self.get("shops").data["results"]}
        a = rows["Shop A"]
        self.assertEqual((a["orders"], a["completed"], a["revenue"], a["collected"], a["outstanding"]),
                         (2, 1, 1700.0, 1000.0, 700.0))
        self.assertEqual((a["vendor_cost"], a["gross_profit"]), (500.0, 500.0))   # the quote-only job is not a cost
        self.assertEqual(rows["Shop B"]["revenue"], 250.0)                        # cancelled order left out
        self.assertEqual(self.get("shops").data["results"][0]["name"], "Shop A")  # biggest revenue first

    def test_shop_filter(self):
        rows = self.get("shops", shop=self.b.id).data["results"]
        self.assertEqual([r["name"] for r in rows], ["Shop B"])

    def test_order_expenses_reduce_profit_everywhere(self):
        ShopOrderExpense.objects.create(order=self.o1, expense_date=timezone.localdate(), category="delivery", amount=40)
        ShopOrderExpense.objects.create(order=self.o1, expense_date=timezone.localdate(), category="other", amount=10)
        home = self.admin.get(HOME).data["summary"]
        self.assertEqual((home["order_expenses"], home["gross_profit"]), (50.0, 1000.0 - 500.0 - 50.0))
        s = self.get("shops").data
        self.assertEqual(s["summary"]["gross_profit"], home["gross_profit"])
        a = {r["name"]: r for r in s["results"]}["Shop A"]
        self.assertEqual((a["order_expenses"], a["gross_profit"]), (50.0, 450.0))
        dash = self.admin.get("/api/dashboard/overview/").data["finance"]
        self.assertEqual((dash["order_expenses"], dash["gross_profit"]), (50.0, home["gross_profit"]))

    # ---- vendors
    def test_vendor_rows(self):
        data = self.get("vendors").data
        rows = {r["name"]: r for r in data["results"]}
        self.assertEqual((rows["V1"]["jobs"], rows["V1"]["completed"], rows["V1"]["completion_rate"], rows["V1"]["paid"]),
                         (1, 1, 100.0, 300.0))
        self.assertEqual((rows["V2"]["jobs"], rows["V2"]["active"], rows["V2"]["completed"]), (1, 1, 0))
        self.assertEqual(data["summary"]["paid"], 500.0)
        self.assertEqual(data["summary"]["vendors"], 2)

    def test_vendor_delayed_and_filter(self):
        VendorJob.objects.filter(vendor=self.v2).update(due_date=timezone.localdate() - timedelta(days=2))
        rows = self.get("vendors", vendor=self.v2.id).data["results"]
        self.assertEqual([(r["name"], r["delayed"]) for r in rows], [("V2", 1)])

    def test_quote_only_vendor_not_listed(self):
        VendorJob.objects.filter(vendor=self.v2).delete()
        self.assertEqual([r["name"] for r in self.get("vendors").data["results"]], ["V1"])

    # ---- work
    def test_work_split_adds_up(self):
        data = self.get("work").data
        rows = {r["name"]: r for r in data["results"]}
        # Cards: 400 of order 1 + all 700 (final price) of order 2;  Flex: 600;  Banner: 250 (equal split, one line)
        self.assertAlmostEqual(rows["Cards"]["sales"], 1100.0, places=2)
        self.assertAlmostEqual(rows["Flex"]["sales"], 600.0, places=2)
        self.assertAlmostEqual(rows["Banner"]["sales"], 250.0, places=2)
        self.assertEqual((rows["Cards"]["qty"], rows["Cards"]["orders"]), (150, 2))
        # V1's 300 is split 40 / 60 over Cards / Flex; V2's 200 all goes to Cards
        self.assertAlmostEqual(rows["Cards"]["cost"], 320.0, places=2)
        self.assertAlmostEqual(rows["Flex"]["cost"], 180.0, places=2)
        self.assertAlmostEqual(rows["Cards"]["profit"], 780.0, places=2)
        s = data["summary"]
        home = self.admin.get(HOME).data["summary"]
        self.assertAlmostEqual(s["sales"], home["revenue"], places=2)
        self.assertAlmostEqual(s["cost"], home["vendor_cost"], places=2)
        self.assertEqual(data["results"][0]["name"], "Cards")

    def test_period_filter(self):
        old = timezone.now() - timedelta(days=90)
        ShopOrder.objects.filter(pk=self.o1.pk).update(created_at=old)
        d = self.get("shops").data["summary"]
        self.assertEqual(d["orders"], 2)                                   # o1 is outside this month

    def test_direct_customer_source_is_empty(self):
        self.assertEqual(self.get("shops", source="customer").data["results"], [])

    # ---- exports
    def test_exports(self):
        for kind in ("shops", "vendors", "work"):
            x = self.admin.get(url(kind) + "export/", {"file": "xlsx"})
            self.assertEqual(x.status_code, 200)
            self.assertTrue(x.content.startswith(b"PK"))                  # a real .xlsx (zip)
            p = self.admin.get(url(kind) + "export/", {"file": "pdf"})
            self.assertEqual(p.status_code, 200)
            self.assertTrue(p.content.startswith(b"%PDF"))
