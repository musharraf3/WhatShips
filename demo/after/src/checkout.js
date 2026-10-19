// The fix: the browser talks only to our own server. The payments key lives
// there and never enters the bundle.
export async function checkout(cart) {
  const response = await fetch("/api/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items: cart.items }),
  });
  return response.json();
}
