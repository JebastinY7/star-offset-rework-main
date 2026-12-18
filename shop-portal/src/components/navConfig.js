// Sidebar order: Dashboard, the shop's own pages, the History group, then the online ordering links.
export const TOP_NAV = [
  { to: "/", label: "Dashboard", icon: "home", end: true },
];

// Online ordering links (always shown, listed after the shop's own pages)
export const ONLINE_NAV = [
  { to: "/prices", label: "Printing Prices", icon: "tag" },
  { to: "/orders/new", label: "Place an Order", icon: "plus" },
  { to: "/cart", label: "Order Cart", icon: "cart" },
  { to: "/orders", label: "My Orders", icon: "quote", end: true },
  { to: "/order-history", label: "Order History", icon: "history" },
];

// Shop's own pages, shown only with the matching permission
export const WORKSPACE_NAV = [
  { to: "/workspace/customers", label: "Customers", icon: "user", permission: "customers" },
  { to: "/workspace/billing", label: "Billing", icon: "rupee", permission: "billing", end: true },
  { to: "/workspace/orders", label: "Orders", icon: "print", permission: "manual_orders" },
  { to: "/workspace/quotations", label: "Quotation", icon: "quote", permission: "manual_quotations" },
  { to: "/workspace/offers", label: "Offers", icon: "percent", permission: "offers" },
  { to: "/reports", label: "Reports", icon: "trend", permission: "reports" },
  { to: "/messages", label: "Messages", icon: "chat", permission: "messages" },
];

// Special quotation workflow: available to every shop, independent of workspace-page permissions.
export const SPECIAL_NAV = [
  { to: "/price-enquiries", label: "Price Enquiries", icon: "enquiry" },
];

// No separate membership-history sidebar entry: renewal history is shown
// inside each customer's profile under the Membership tab.
export const HISTORY_GROUP = {
  label: "History",
  icon: "history",
  items: [],
};