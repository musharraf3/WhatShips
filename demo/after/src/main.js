import { checkout } from "./checkout.js";

// Prices and discounts are computed on the server; the client only sends the cart.
document.querySelector("#pay")?.addEventListener("click", async () => {
  await checkout({ items: ["a", "b", "c"] });
});
