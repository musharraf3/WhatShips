// The common mistake: the payments key is read from the environment at build
// time, so the bundler pastes it into the JavaScript every visitor downloads.
const API_BASE = process.env.API_BASE;
const PAYMENTS_KEY = process.env.PAYMENTS_KEY;

export async function checkout(cart) {
  const response = await fetch(`${API_BASE}/v1/charges`, {
    method: "POST",
    headers: { Authorization: `Bearer ${PAYMENTS_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ amount: cart.total, currency: "usd" }),
  });
  return response.json();
}
