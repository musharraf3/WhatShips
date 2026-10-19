// Runs on the server (not bundled). The key comes from the server's own
// environment and the discount rules stay private.
export async function handleCheckout(request, env) {
  const { items } = await request.json();
  const total = priceOf(items);
  return fetch("https://payments.example-provider.com/v1/charges", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.PAYMENTS_KEY}` },
    body: JSON.stringify({ amount: total, currency: "usd" }),
  });
}

const priceOf = (items) => items.length * 80 * (items.length >= 3 ? 0.85 : 1);
