"""An accepted special price enquiry becomes a normal shop order (ORD-xxxx), exactly once."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Shop, ShopOrder, SpecialPriceEnquiry


class EnquiryToOrder(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser("boss", password="x")
        self.shop = Shop.objects.create(user=User.objects.create_user("shopper", password="x"), name="Shop A",
                                        owner_name="A", phone="9000000001", email="a@x.com")
        self.admin, self.shopper = APIClient(), APIClient()
        self.admin.force_authenticate(self.staff)
        self.shopper.force_authenticate(self.shop.user)
        self.enq = SpecialPriceEnquiry.objects.create(shop=self.shop, work_name="Wedding cards", quantity=500,
                                                      specifications="Gold foil")

    def quote(self):
        self.admin.post(f"/api/admin/price-enquiries/{self.enq.pk}/", {"action": "send_quote", "quoted_total": "5000"}, format="json")

    def test_shop_accepts_quote(self):
        self.quote()
        self.assertEqual(ShopOrder.objects.count(), 0)  # nothing yet: only a quotation
        r = self.shopper.post(f"/api/shop/price-enquiries/{self.enq.pk}/", {"action": "accept"}, format="json")
        self.assertEqual(r.status_code, 200)
        order = ShopOrder.objects.get(enquiry=self.enq)
        self.assertEqual((order.shop, order.status, str(order.final_amount)), (self.shop, "awaiting_payment", "5000.00"))
        item = order.items.get()
        self.assertEqual((item.service_name, item.qty, item.kind), ("Wedding cards", 500, "enquiry"))
        self.assertEqual(r.data["order_no"], order.order_no)
        # visible to the shop and to staff, and marked as coming from the enquiry
        mine = self.shopper.get("/api/shop/orders/").data["results"]
        self.assertEqual(mine[0]["enquiry_no"], self.enq.request_no)
        staff = self.admin.get("/api/admin/shop-orders/").data["results"]
        self.assertEqual(staff[0]["enquiry_no"], self.enq.request_no)
        self.assertEqual(self.admin.get("/api/admin/shop-orders/?q=" + self.enq.request_no).data["total_count"], 1)

    def test_admin_accepts_shop_offer(self):
        self.quote()
        self.shopper.post(f"/api/shop/price-enquiries/{self.enq.pk}/", {"action": "propose_price", "quoted_total": "4000"}, format="json")
        self.assertEqual(ShopOrder.objects.count(), 0)
        r = self.admin.post(f"/api/admin/price-enquiries/{self.enq.pk}/", {"action": "accept_shop_offer"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(str(ShopOrder.objects.get(enquiry=self.enq).final_amount), "4000.00")

    def test_rejected_makes_no_order_and_never_duplicates(self):
        self.quote()
        self.shopper.post(f"/api/shop/price-enquiries/{self.enq.pk}/", {"action": "accept"}, format="json")
        again = self.shopper.post(f"/api/shop/price-enquiries/{self.enq.pk}/", {"action": "accept"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(ShopOrder.objects.filter(enquiry=self.enq).count(), 1)
        other = SpecialPriceEnquiry.objects.create(shop=self.shop, work_name="Flyers", quantity=10)
        self.admin.post(f"/api/admin/price-enquiries/{other.pk}/", {"action": "send_quote", "quoted_total": "100"}, format="json")
        self.shopper.post(f"/api/shop/price-enquiries/{other.pk}/", {"action": "reject"}, format="json")
        self.assertFalse(ShopOrder.objects.filter(enquiry=other).exists())
