import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import ChangePassword from "./pages/ChangePassword";
import ForcePassword from "./pages/ForcePassword";
import ForgotPassword from "./pages/ForgotPassword";
import ForgotUserId from "./pages/ForgotUserId";
import ContactSupport from "./pages/ContactSupport";
import MyOrders from "./pages/MyOrders";
import OrderDetail from "./pages/OrderDetail";
import Invoice from "./pages/Invoice";
import OrderHistory from "./pages/OrderHistory";
import PlaceOrder from "./pages/PlaceOrder";
import ShopProfile from "./pages/ShopProfile";
import OrderCart from "./pages/OrderCart";
import PrintingPrices from "./pages/PrintingPrices";
import ServiceDetail from "./pages/ServiceDetail";
import PrintingServiceDetail from "./pages/PrintingServiceDetail";
import SetPassword from "./pages/SetPassword";
import Wallet from "./pages/Wallet";
import ShopSettings from "./pages/Settings";
// base styles first: the page stylesheets imported below must override them (same order as the admin app)
import "./workspace/workspaceBase.css";
import WorkspaceBilling from "./workspace/pages/Billing";
import WorkspaceCustomers from "./workspace/pages/Customers";
import WorkspaceCustomerDetail from "./workspace/pages/CustomerDetail";
import WorkspaceOrders from "./workspace/pages/Orders";
import WorkspaceOrderForm from "./workspace/pages/OrderForm";
import WorkspaceQuotations from "./workspace/pages/Quotations";
import WorkspaceQuotationForm from "./workspace/pages/QuotationForm";
import WorkspaceQuotationBill from "./workspace/pages/QuotationBill";
import WorkspaceInvoice from "./workspace/pages/Invoice";
import WorkspaceBillHistory from "./workspace/pages/BillHistory";
import WorkspaceBillDetail from "./workspace/pages/BillDetail";
import ShopOffers from "./workspace/pages/Offers";
import ShopReports from "./pages/Reports";
import ShopMessages from "./pages/Messages";
import PriceEnquiries from "./pages/PriceEnquiries";

// the Customers pages are open to a shop that has any workspace module (same rule as the backend)
const CUSTOMER_MODULES = ["customers", "billing", "manual_orders", "manual_quotations", "membership", "offers"];

// module: one permission key, or a list where any one is enough
function RequireModule({ module, children }) {
  const { shop } = useAuth();
  const keys = Array.isArray(module) ? module : [module];
  if (!keys.some((k) => shop?.permissions?.[k])) return <Navigate to="/" replace />;
  return children;
}

function Workspace({ module, children }) {
  const page = <div className="workspace-ui">{children}</div>;
  return module ? <RequireModule module={module}>{page}</RequireModule> : page;
}

function RequireShop({ children }) {
  const { shop } = useAuth();
  const location = useLocation();
  if (shop === undefined) return <div className="center-screen muted">Loading…</div>;
  if (!shop) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (shop.must_change_password) return <ForcePassword />; // temporary password: choose your own first
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/forgot-user-id" element={<ForgotUserId />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/setup-password/:uid/:token" element={<SetPassword />} />
      <Route element={<RequireShop><Layout /></RequireShop>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/prices" element={<PrintingPrices />} />
        <Route path="/prices/printing" element={<PrintingServiceDetail />} />
        <Route path="/prices/:kind/:id" element={<ServiceDetail />} />
        <Route path="/cart" element={<OrderCart />} />
        <Route path="/wallet" element={<Wallet />} />
        <Route path="/orders/new" element={<PlaceOrder />} />
        <Route path="/orders" element={<MyOrders />} />
        <Route path="/orders/:id" element={<OrderDetail />} />
        <Route path="/orders/:id/invoice" element={<Invoice />} />
        <Route path="/order-history" element={<OrderHistory />} />
        <Route path="/workspace/customers" element={<Workspace module={CUSTOMER_MODULES}><WorkspaceCustomers /></Workspace>} />
        <Route path="/workspace/customers/:id" element={<Workspace module={CUSTOMER_MODULES}><WorkspaceCustomerDetail /></Workspace>} />
        <Route path="/workspace/billing" element={<Workspace module="billing"><WorkspaceBillHistory /></Workspace>} />
        <Route path="/workspace/billing/new" element={<Workspace module="billing"><WorkspaceBilling /></Workspace>} />
        <Route path="/workspace/billing/:billId/edit" element={<Workspace module="billing"><WorkspaceBilling /></Workspace>} />
        <Route path="/workspace/invoice/:id" element={<Workspace module="billing"><WorkspaceInvoice /></Workspace>} />
        <Route path="/workspace/history" element={<Navigate to="/workspace/billing" replace />} />
        <Route path="/workspace/history/:id" element={<Workspace module="billing"><WorkspaceBillDetail /></Workspace>} />
        <Route path="/workspace/offers/:view?" element={<Workspace><ShopOffers /></Workspace>} />
        <Route path="/workspace/orders" element={<Workspace module="manual_orders"><WorkspaceOrders /></Workspace>} />
        <Route path="/workspace/manual-orders" element={<Workspace module="manual_orders"><WorkspaceOrders /></Workspace>} />
        <Route path="/workspace/orders/new" element={<Workspace module="manual_orders"><WorkspaceOrderForm /></Workspace>} />
        <Route path="/workspace/orders/:orderId/edit" element={<Workspace module="manual_orders"><WorkspaceOrderForm /></Workspace>} />
        <Route path="/workspace/quotations" element={<Workspace module="manual_quotations"><WorkspaceQuotations /></Workspace>} />
        <Route path="/workspace/manual-quotations" element={<Workspace module="manual_quotations"><WorkspaceQuotations /></Workspace>} />
        <Route path="/workspace/quotations/new" element={<Workspace module="manual_quotations"><WorkspaceQuotationForm /></Workspace>} />
        <Route path="/workspace/quotations/:quotationId/edit" element={<Workspace module="manual_quotations"><WorkspaceQuotationForm /></Workspace>} />
        <Route path="/workspace/quotations/:id/bill" element={<Workspace module="manual_quotations"><WorkspaceQuotationBill /></Workspace>} />
        <Route path="/reports" element={<RequireModule module="reports"><ShopReports /></RequireModule>} />
        <Route path="/messages/:phone?" element={<RequireModule module="messages"><ShopMessages /></RequireModule>} />
        <Route path="/price-enquiries" element={<PriceEnquiries />} />
        <Route path="/settings" element={<RequireModule module="staff"><ShopSettings /></RequireModule>} />
        <Route path="/profile" element={<ShopProfile />} />
        <Route path="/change-password" element={<ChangePassword />} />
        <Route path="/contact" element={<ContactSupport />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}