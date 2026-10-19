import { checkout } from "./checkout.js";

// Pricing rules the business would rather competitors did not read.
const discountFor = (cart) => (cart.items.length >= 3 ? 0.15 : cart.total > 200 ? 0.1 : 0);

document.querySelector("#pay")?.addEventListener("click", async () => {
  const cart = { items: ["a", "b", "c"], total: 240 };
  cart.total = Math.round(cart.total * (1 - discountFor(cart)));
  await checkout(cart);
});
