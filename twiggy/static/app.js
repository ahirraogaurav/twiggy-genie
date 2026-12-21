"use strict";

const $ = (id) => document.getElementById(id);
const API = {
  signup: "/api/auth/signup", login: "/api/auth/login", demo: "/api/eval/token",
  profile: "/api/profile", chat: "/api/chat", cart: "/api/cart", orders: "/api/orders"
};
const ALLERGENS = [
  ["peanut", "Peanut"], ["tree_nut", "Tree nuts"], ["gluten", "Gluten"],
  ["dairy", "Dairy"], ["egg", "Egg"], ["soy", "Soy"], ["shellfish", "Shellfish"]
];
const DIETS = { veg: "Vegetarian", jain: "Jain", eggetarian: "Eggetarian", nonveg: "Non-vegetarian" };
const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const CONFIRM_LABELS = {
  budget_confirmation: "Approve higher budget",
  preview: "Confirm order", extra_confirmation: "Confirm higher amount",
  cancel_confirmation: "Confirm cancellation"
};
const YES = /^(yes|y|confirm|okay|ok|sure|haan|हाँ|go ahead)[!. ]*$/i;
const state = {
  token: null, profile: null, cart: null, currentOrder: null,
  authMode: "login", busy: false, loadingAuth: false, pendingAction: null,
  actionBox: null, view: "chat", pollTimer: null, pollGeneration: 0, sessionGeneration: 0,
  toastTimer: null, ordersGeneration: 0, cartGeneration: 0
};

function node(tag, className, content) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (content !== undefined) el.textContent = String(content);
  return el;
}
function button(text, className, onClick) {
  const el = node("button", className, text);
  el.type = "button"; el.addEventListener("click", onClick);
  return el;
}
const money = n => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(Number(n) || 0);
const labelAllergen = a => ALLERGENS.find(([key]) => key === a)?.[1] || String(a);
const titleStatus = s => String(s || "UNKNOWN").toLowerCase().replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase());
function listOrders(data) { return Array.isArray(data) ? data : (data?.orders || data?.result || []); }
function showError(el, message) { el.textContent = message || ""; el.hidden = !message; }
function toast(message) {
  $("toast").textContent = message; $("toast").hidden = false;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4200);
}
function saveToken(token) {

  state.token = token;

  if (token) {
    sessionStorage.setItem(
      "twiggy_genie_token",
      token
    );
  } else {
    sessionStorage.removeItem(
      "twiggy_genie_token"
    );
  }
}

function getStoredToken() {

  return sessionStorage.getItem(
    "twiggy_genie_token"
  );

}
function headerJSON(auth = true) {
  const headers = { "Content-Type": "application/json" };
  if (auth && state.token) headers.Authorization = "Bearer " + state.token;
  return headers;
}
async function responseError(response) {
  let detail;
  try {
    const payload = await response.json();
    detail = payload.detail || payload.error || payload.message;
    if (Array.isArray(detail)) detail = detail.map(d => (d.loc?.slice(-1).join(" ") || "field") + ": " + d.msg).join("; ");
    if (typeof detail === "object") detail = JSON.stringify(detail);
  } catch (_) { }
  return String(detail || ("Request failed (HTTP " + response.status + ")"));
}
async function api(path, { method = "GET", body, auth = true } = {}) {
  const generation = state.sessionGeneration;
  const res = await fetch(path, {
    method, headers: headerJSON(auth), cache: "no-store",
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
  if (auth && generation !== state.sessionGeneration) throw new Error("Session changed");
  if (!res.ok) {
    const message = await responseError(res);
    if (res.status === 401 && auth) { endSession(); toast("Your session expired. Please sign in again."); }
    throw new Error(message);
  }
  if (res.status === 204) return null;
  return res.json();
}
function makeAllergens(container, selected = []) {
  container.replaceChildren();
  for (const [key, title] of ALLERGENS) {
    const label = node("label", "allergy-choice");
    const input = node("input");
    input.type = "checkbox"; input.name = "allergens"; input.value = key; input.checked = selected.includes(key);
    label.append(input, node("span", "", title)); container.append(label);
  }
}
function readAllergens(form) {
  return [...form.querySelectorAll('input[name="allergens"]:checked')].map(input => input.value);
}
function setAuthMode(mode) {
  state.authMode = mode; const signup = mode === "signup";
  const confirmation = $("confirm-password");

  confirmation.disabled = !signup;
  confirmation.required = signup;
  confirmation.value = "";

  $("auth-form").elements.name.required = signup;

  $("password-match-message").textContent = "";

  confirmation.type = "password";

  $("confirm-password-toggle").textContent = "Show";

  $("confirm-password-toggle").setAttribute(
    "aria-pressed",
    "false"
  );
  $("auth-title").textContent = signup ? "Create your account" : "Welcome back";
  $("auth-title").nextElementSibling.textContent = signup ? "Set your dietary preferences before ordering." : "Sign in to your food assistant.";
  $("login-tab").classList.toggle("selected", !signup); $("signup-tab").classList.toggle("selected", signup);
  $("login-tab").setAttribute("aria-pressed", String(!signup));
  $("signup-tab").setAttribute("aria-pressed", String(signup));
  $("forgot-password-button").hidden = signup;
  document.querySelector(".signup-field").hidden = !signup;
  $("signup-fields").hidden = !signup;
  $("auth-form").elements.password.minLength =
    signup ? 15 : 1;

  updateSignupPasswordLength();
  $("auth-form").elements.password.autocomplete = signup ? "new-password" : "current-password";
  $("auth-submit").textContent = signup ? "Create account" : "Sign in";
  showError($("auth-error"), "");
}
function setAuthLoading(on) {
  state.loadingAuth = on;
  ["auth-submit", "demo-button", "login-tab", "signup-tab"].forEach(id => $(id).disabled = on);
  $("auth-submit").textContent = on ? "Please wait…" : (state.authMode === "signup" ? "Create account" : "Sign in");
}
async function authenticate(event) {
  event.preventDefault(); if (state.loadingAuth) return;
  const form = $("auth-form"), fields = form.elements;
  const signup = state.authMode === "signup";
  if (
    signup &&
    fields.password.value !== fields.confirm_password.value
  ) {

    showError(
      $("auth-error"),
      "Passwords do not match."
    );

    fields.confirm_password.focus();

    return;

  }
  const payload = { email: fields.email.value.trim(), password: fields.password.value };
  if (signup) Object.assign(payload, {
    name: fields.name.value.trim() || "Food explorer",
    city: fields.city.value, diet: fields.diet.value, budget: Number(fields.budget.value || 500),
    address: fields.address.value.trim(), allergens: readAllergens(form)
  });
  showError($("auth-error"), ""); setAuthLoading(true);
  try {
    const result = await api(signup ? API.signup : API.login, { method: "POST", body: payload, auth: false });
    if (!result?.token) throw new Error("The authentication endpoint did not return a token.");
    $("auth-form").elements.password.value = "";
    await openApp(result.token);
  } catch (e) { showError($("auth-error"), e.message); }
  finally { setAuthLoading(false); }
}
let guestPendingPrompt = null;

const guestFoods = {

  dosa: {
    name: "Mysore Masala Dosa",
    restaurant: "Sweet Corner 85",
    price: 272,
    eta: 22,
    details: "Vegetarian · No listed allergens"
  },

  paneer: {
    name: "Kadai Paneer",
    restaurant: "Tadka Cafe 73",
    price: 272,
    eta: 30,
    details: "Vegetarian · Contains dairy"
  }

};

const guestState = {
  item: null,
  quantity: 1,
  reviewed: false
};


function guestMessage(role, text) {

  const message = document.createElement("div");

  message.className = role === "user"
    ? "guest-user-message"
    : "guest-genie-message";

  message.textContent = text;

  const messages =
    document.getElementById("guest-messages");

  messages.appendChild(message);

  messages.scrollTop = messages.scrollHeight;

}


function updateGuestCart() {

  const cart = $("guest-cart-items");

  const item = guestState.item;

  if (!item) {

    cart.textContent = "Your sample cart is empty.";

    $("guest-total").textContent = "₹0";

    $("guest-cart-note").textContent = "";

    $("guest-review").disabled = true;

    $("guest-confirm").disabled = true;

    return;
  }

  const total =
    item.price * guestState.quantity;

  cart.textContent =
    `${guestState.quantity} × ${item.name}\n` +
    `${item.restaurant}\n` +
    `${item.details}\n` +
    `Estimated delivery: ${item.eta} minutes`;

  cart.style.whiteSpace = "pre-line";

  $("guest-total").textContent = `₹${total}`;

  if (total > 500) {

    $("guest-cart-note").textContent =
      "Above the example ₹500 budget. " +
      "The full agent requires additional approval.";

  } else {

    $("guest-cart-note").textContent = "";

  }

  $("guest-review").disabled = false;

  $("guest-confirm").disabled =
    !guestState.reviewed;

}


function guestAuth(mode = "login") {

  if (guestState.item && guestState.reviewed) {

    guestPendingPrompt =
      `Order ${guestState.quantity} ` +
      `${guestState.item.name}`;

  } else {

    guestPendingPrompt = null;

  }

  $("guest-demo").close();

  openCustomerAuth(mode);

  $("auth-title").scrollIntoView({
    behavior: "smooth",
    block: "center"
  });

  $("auth-form").elements.email.focus({
    preventScroll: true
  });

}


function handleGuestMessage(text) {

  text = text.trim();

  if (!text) return;

  guestMessage("user", text);

  const command = text.toLowerCase();

  if (
    command === "dosa" ||
    command === "spicy dosa"
  ) {

    guestState.item = guestFoods.dosa;

    guestState.quantity = 1;

    guestState.reviewed = false;

    guestMessage(
      "genie",
      "Here's an example: Mysore Masala Dosa " +
      "for ₹272, estimated at 22 minutes. " +
      "You can review your sample cart."
    );

  } else if (
    command === "paneer" ||
    command === "paneer dinner"
  ) {

    guestState.item = guestFoods.paneer;

    guestState.quantity = 1;

    guestState.reviewed = false;

    guestMessage(
      "genie",
      "Here's an example: Kadai Paneer " +
      "for ₹272, estimated at 30 minutes. " +
      "This example contains dairy."
    );

  } else if (
    command === "make it two" ||
    command === "two"
  ) {

    if (!guestState.item) {

      guestMessage(
        "genie",
        "Please choose a sample dish first."
      );

    } else {

      guestState.quantity = 2;

      guestState.reviewed = false;

      guestMessage(
        "genie",
        "I've updated your sample cart to " +
        "two portions. Review the new total."
      );

    }

  } else if (command === "review cart") {

    if (!guestState.item) {

      guestMessage(
        "genie",
        "Your sample cart is empty."
      );

    } else {

      guestState.reviewed = true;

      const total =
        guestState.item.price *
        guestState.quantity;

      guestMessage(
        "genie",
        `Your sample order total is ₹${total}. ` +
        "Sign in or create an account to " +
        "continue with the real food assistant."
      );

    }

  } else if (
    command === "yes" ||
    command === "confirm" ||
    command === "confirm order"
  ) {

    if (guestState.reviewed) {

      guestMessage(
        "genie",
        "Please sign in to continue."
      );

      guestAuth("login");

    } else {

      guestMessage(
        "genie",
        "Review your sample cart first."
      );

    }

  } else if (
    command === "history" ||
    command === "my orders" ||
    command === "track my order"
  ) {

    guestMessage(
      "genie",
      "Sign in to view your own saved " +
      "orders and tracking information."
    );

  } else {

    guestMessage(
      "genie",
      "This is a limited interactive preview. " +
      "Try dosa, paneer, make it two, " +
      "or review cart. Sign in for full AI assistance."
    );

  }

  updateGuestCart();

}


function startDemo() {

  $("guest-demo").showModal();

  updateGuestCart();

  document
    .querySelectorAll("[data-demo-command]")
    .forEach(button => {

      button.onclick = () => {

        handleGuestMessage(
          button.dataset.demoCommand
        );

      };

    });

  $("guest-chat-form").onsubmit = event => {

    event.preventDefault();

    const input = $("guest-input");

    handleGuestMessage(input.value);

    input.value = "";

  };

  $("guest-review").onclick = () => {

    handleGuestMessage("review cart");

  };

  $("guest-confirm").onclick = () => {

    if (guestState.reviewed) {

      guestAuth("login");

    }

  };

  $("guest-register").onclick = () => {

    guestAuth("signup");

  };

  $("guest-close").onclick = () => {

    $("guest-demo").close();

  };

}
async function openApp(token) {
  state.sessionGeneration++;
  const generation = state.sessionGeneration;
  saveToken(token);
  try {
    state.profile = await api(API.profile);
    if (state.sessionGeneration !== generation) return;
    $("home-screen").hidden = true;
    $("auth-screen").hidden = true;
    $("app-shell").hidden = false;
    applyProfile(state.profile);
    await loadCart();
    if (
      state.sessionGeneration === generation &&
      guestPendingPrompt &&
      state.token
    ) {

      $("message").value = guestPendingPrompt;

      $("message").dispatchEvent(
        new Event("input")
      );

      guestPendingPrompt = null;

    }
    if (state.sessionGeneration === generation) loadOrders(true);
  } catch (e) {

    if (state.sessionGeneration === generation) {

      console.error("Session loading failed:", e);

      state.profile = null;
      state.cart = null;

      $("app-shell").hidden = true;

      if ($("session-restore").hidden) {
        $("auth-screen").hidden = false;
      }

    }

    throw e;
  }
}
function endSession() {
  resetAccountSecurityForms();

  sessionStorage.removeItem(
    "twiggy_active_view"
  );

  $("session-restore").hidden = true;
  favoritesRequestId++;

  $("favorites-list")?.replaceChildren();
  resetVoice();
  state.sessionGeneration++; stopPolling(); saveToken(null);
  state.profile = null; state.cart = null; state.currentOrder = null; state.pendingAction = null;
  state.cartGeneration++; state.ordersGeneration++;
  if (state.actionBox) state.actionBox.replaceChildren();
  state.actionBox = null;
  $("conversation").querySelectorAll(".message").forEach(x => x.remove());
  $("welcome").hidden = false; $("delivery-card").hidden = true;
  $("orders-list").replaceChildren(); $("message").value = "";
  $("auth-form").reset(); setAuthMode("login");
  setView("chat", false); setBusy(false);
  showPublicHome();
}
function applyProfile(profile) {
  const securitySection = document.querySelector(
    ".account-security"
  );

  if (securitySection) {

    securitySection.hidden = !profile.email;

  }
  const name = profile.name || "Food explorer";
  $("profile-name-input").value = name;
  $("header-name").textContent = name;

  $("header-avatar").textContent = name
    .split(/\s+/)
    .slice(0, 2)
    .map(word => word[0])
    .join("")
    .toUpperCase();
  $("welcome-name").textContent = name.split(" ")[0];
  $("sidebar-diet").textContent = DIETS[profile.diet] || profile.diet || "Not specified";
  $("sidebar-allergens").textContent = profile.allergens?.length ? "Avoid: " + profile.allergens.map(labelAllergen).join(", ") : "No allergens specified";
  $("sidebar-budget").textContent = money(profile.budget);
  $("header-city").textContent = profile.city || "Set city";
  $("profile-name").textContent = name;
  $("profile-email").textContent = profile.email || "Demo account";
  $("profile-initial").textContent = name[0]?.toUpperCase() || "G";
  const form = $("profile-form").elements;
  form.city.value = profile.city || "Bengaluru";
  form.diet.value = profile.diet || "veg";
  form.address.value = profile.address || "";
  form.budget.value = profile.budget || 500;
  makeAllergens($("profile-allergens"), profile.allergens || []);
}
async function updateProfile(event) {
  event.preventDefault();
  if (state.busy || !state.profile) return;
  if (state.cart?.items?.length && !window.confirm("Saving new preferences clears the current cart. Continue?")) return;
  const form = $("profile-form"), f = form.elements;
  const sameCity = f.city.value === state.profile.city;
  const sameAddress = f.address.value.trim() === (state.profile.address || "");
  const payload = {
    city: f.city.value, diet: f.diet.value, allergens: readAllergens(form),
    budget: Number(f.budget.value), address: f.address.value.trim(),
    lat: sameCity && sameAddress ? (state.profile.lat ?? null) : null,
    lng: sameCity && sameAddress ? (state.profile.lng ?? null) : null
  };
  setBusy(true); showError($("profile-error"), "");
  try {
    await api(API.profile, { method: "PUT", body: payload });
    state.profile = await api(API.profile);
    applyProfile(state.profile); clearPending(); await loadCart(); toast("Preferences saved.");
  } catch (e) { showError($("profile-error"), e.message); }
  finally { setBusy(false); }
}
// ========================================
// FAVOURITES MANAGEMENT
// ========================================

let favoritesRequestId = 0;

function hasRegisteredAccount() {
  return Boolean(
    state.token && state.profile?.email
  );
}

async function loadFavorites() {

  const container = $("favorites-list");
  const requestId = ++favoritesRequestId;

  if (!hasRegisteredAccount()) {
    container.replaceChildren(
      node("p", "muted",
        "Sign in to view your saved dishes.")
    );
    return;
  }

  container.replaceChildren(
    node("p", "muted",
      "Loading your favourites...")
  );

  try {

    const data = await api("/api/favorites");

    if (
      requestId !== favoritesRequestId ||
      !hasRegisteredAccount()
    ) return;

    renderFavorites(data.favorites || []);

  } catch (error) {

    if (
      requestId === favoritesRequestId &&
      hasRegisteredAccount()
    ) {
      container.replaceChildren(
        node("p", "form-error", error.message)
      );
    }

  }
}


function renderFavorites(favorites) {

  const container = $("favorites-list");

  container.replaceChildren();

  if (!favorites.length) {

    const empty = node(
      "div",
      "favorite-empty"
    );

    empty.append(
      node("div", "", "♡"),
      node("h3", "", "No favourites yet"),
      node("p", "",
        "Save dishes from your cart or order history.")
    );

    empty.append(
      button(
        "Explore food",
        "primary",
        () => setView("chat")
      )
    );

    container.append(empty);

    return;
  }

  for (const dish of favorites) {

    const card = node(
      "article",
      "favorite-card"
    );

    const icon = node(
      "div",
      "favorite-icon",
      "♥"
    );

    const actions = node(
      "div",
      "favorite-actions"
    );

    const addButton = button(
      "Add to cart",
      "primary",
      () => addFavoriteToCart(dish.id)
    );

    const removeButton = button(
      "Remove",
      "secondary",
      () => deleteFavorite(dish.id)
    );

    addButton.disabled = state.busy;
    removeButton.disabled = state.busy;

    actions.append(
      addButton,
      removeButton
    );

    card.append(
      icon,

      node("h3", "", dish.name),

      node(
        "p",
        "",
        dish.restaurant_name || "Restaurant"
      ),

      node(
        "p",
        "",
        `${dish.city || ""} · ★ ${dish.rating}`
      ),

      node(
        "div",
        "favorite-price",
        money(dish.price)
      ),

      actions
    );

    container.append(card);
  }
}


async function saveFavorite(dishId) {

  if (!hasRegisteredAccount()) {
    toast("Sign in to save favourite dishes.");
    return;
  }

  if (state.busy || !dishId) return;

  const generation = state.sessionGeneration;

  setBusy(true);

  try {

    await api(
      "/api/favorites/" +
      encodeURIComponent(dishId),
      { method: "POST" }
    );

    toast("Saved to your favourites!");

    if (state.view === "favorites") {
      await loadFavorites();
    }

  } catch (error) {

    if (generation === state.sessionGeneration) {
      toast(error.message);
    }

  } finally {

    if (generation === state.sessionGeneration) {
      setBusy(false);
    }

  }
}


async function deleteFavorite(dishId) {

  if (
    state.busy ||
    !hasRegisteredAccount()
  ) return;

  const generation = state.sessionGeneration;

  setBusy(true);

  try {

    await api(
      "/api/favorites/" +
      encodeURIComponent(dishId),
      { method: "DELETE" }
    );

    toast("Removed from favourites.");

    await loadFavorites();

  } catch (error) {

    if (generation === state.sessionGeneration) {
      toast(error.message);
    }

  } finally {

    if (generation === state.sessionGeneration) {
      setBusy(false);
    }

  }
}


// Add a saved item using existing commerce API

async function addFavoriteToCart(dishId) {

  if (
    state.busy ||
    !hasRegisteredAccount()
  ) return;

  const generation = state.sessionGeneration;

  let added = false;

  setBusy(true);

  clearPending();

  state.cartGeneration++;

  try {

    const cart = await api(
      "/api/cart",
      {
        method: "POST",
        body: {
          dish_id: dishId,
          quantity: 1,
          operation: "add",
          expected_cart_version:
            state.cart?.version
        }
      }
    );

    renderCart(cart);

    setView("chat", false);

    toast("Dish added to your cart.");

    added = true;

  } catch (error) {

    if (generation === state.sessionGeneration) {
      toast(error.message);
      await loadCart();
    }

  } finally {

    if (generation === state.sessionGeneration) {
      setBusy(false);
    }

  }

  if (
    added &&
    generation === state.sessionGeneration
  ) {
    await sendMessage("Review my cart");
  }
}


// ========================================
// EDIT USER DISPLAY NAME
// ========================================

async function saveDisplayName() {

  if (
    state.busy ||
    !hasRegisteredAccount()
  ) return;

  const name = $("profile-name-input")
    .value.trim();

  if (!name || name.length > 100) {
    toast("Enter a valid name.");
    return;
  }

  const generation = state.sessionGeneration;

  setBusy(true);

  try {

    const result = await api(
      "/api/profile/name",
      {
        method: "PUT",
        body: { name }
      }
    );

    state.profile.name = result.name;

    const initials = result.name
      .split(/\s+/)
      .slice(0, 2)
      .map(word => word[0])
      .join("")
      .toUpperCase();

    $("header-name").textContent = result.name;

    $("header-avatar").textContent = initials;

    $("profile-name").textContent = result.name;

    $("profile-initial").textContent = initials;

    $("welcome-name").textContent =
      result.name.split(/\s+/)[0];

    $("profile-name-input").value = result.name;

    toast("Your profile name has been updated.");

  } catch (error) {

    if (generation === state.sessionGeneration) {
      toast(error.message);
    }

  } finally {

    if (generation === state.sessionGeneration) {
      setBusy(false);
    }

  }
}
function setView(view, refresh = true) {
  if (view !== "chat") {

    stopVoiceInput();

    stopVoiceReply();
  }
  state.view = view;
  if (state.token && state.profile) {

    sessionStorage.setItem(
      "twiggy_active_view",
      view
    );

  }
  const headings = {

    chat: [
      "Genie chat",
      "Your personal food assistant"
    ],

    orders: [
      "Order history",
      "Track deliveries and review previous orders"
    ],

    favorites: [
      "My favourites",
      "Find the food you love"
    ],

    profile: [
      "My profile",
      "Manage your account and food preferences"
    ]

  };
  for (const key of Object.keys(headings)) $(key + "-view").hidden = key !== view;
  $("page-heading").textContent = headings[view][0];
  $("top-subtitle").textContent = headings[view][1];
  document.querySelectorAll(".nav button").forEach(b => {
    const active = b.dataset.view === view; b.classList.toggle("active", active);
    if (active) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (view === "orders" && refresh && state.token) loadOrders();
  if (view === "profile" && state.profile && refresh) applyProfile(state.profile);
  if (view === "favorites" && refresh) {
    loadFavorites();
  }
}
function clearPending() {
  state.pendingAction = null;
  if (state.actionBox) { state.actionBox.replaceChildren(); state.actionBox.hidden = true; }
  state.actionBox = null;
}
function updateControls() {
  $("message").disabled = state.busy;
  $("send-button").disabled = state.busy;
  $("signout").disabled = state.busy;
  $("refresh-cart").disabled = state.busy;
  $("save-profile").disabled = state.busy;
  $("review-cart").disabled = state.busy || !state.cart?.items?.length;
  document.querySelectorAll(".suggestion,.remove-button,.order-buttons button,.message-actions button,#track-current").forEach(b => b.disabled = state.busy);
  refreshVoiceControls();
  document.querySelectorAll(
    ".save-favorite, .favorite-actions button, #save-display-name"
  ).forEach(button => {
    button.disabled = state.busy;
  });
}
function setBusy(on) { state.busy = on; $("busy-message").hidden = !on; updateControls(); }
function renderCart(cart) {
  state.cart = cart;
  const items = cart?.items || [];
  $("cart-count").textContent = String(items.reduce((sum, x) => sum + Number(x.quantity || 0), 0));
  if ($("mobile-cart-count")) $("mobile-cart-count").textContent = $("cart-count").textContent;
  const list = $("cart-items"); list.replaceChildren();
  if (!items.length) {
    const empty = node("div", "empty-cart");
    empty.append(node("span", "", "▢"), node("strong", "", "Your cart is empty"), node("p", "", "Ask Genie to find something delicious."));
    list.append(empty);
  }
  for (const item of items) {
    const dish = item.dish || {}, row = node("article", "cart-item"), initial = node("div", "item-icon", String(dish.name || "Food").split(/\s+/).slice(0, 2).map(x => x[0]).join(""));
    const info = node("div", "cart-item-info");
    info.append(node("h3", "", dish.name || "Dish"), node("p", "", dish.restaurant_name || "Restaurant"),
      node("p", "", item.quantity + " × " + money(dish.price) + " · " + (DIETS[dish.veg_type] || (dish.veg_type === "egg" ? "Contains egg" : dish.veg_type || ""))));
    const bottom = node("div", "item-bottom");
    const remove = button("Remove", "remove-button", () => removeItem(dish.id)); remove.setAttribute("aria-label", "Remove " + dish.name);
    bottom.append(node("strong", "", money(item.subtotal)), remove); info.append(bottom);
    if (dish.id && hasRegisteredAccount()) {

      const favoriteButton = button(
        "♡ Save favourite",
        "save-favorite",
        () => saveFavorite(dish.id)
      );

      favoriteButton.disabled = state.busy;

      info.append(favoriteButton);
    }
    row.append(initial, info); list.append(row);
  }
  $("cart-summary").hidden = !items.length;
  $("cart-eta").textContent = (cart?.eta_minutes || 0) + " min";
  $("cart-budget").textContent = money(cart?.budget ?? state.profile?.budget);
  $("cart-total").textContent = money(cart?.total);
  $("budget-warning").hidden = !cart?.budget_exceeded;
  if (!items.length) clearPendingIfCartEmpty();
  updateControls();
}
function clearPendingIfCartEmpty() {
  if (state.pendingAction === "preview" || state.pendingAction === "extra_confirmation") clearPending();
}
async function loadCart() {
  const generation = ++state.cartGeneration;
  showError($("cart-error"), "");
  try {
    const cart = await api(API.cart);
    if (state.cartGeneration === generation && state.token) renderCart(cart);
  } catch (e) { if (state.cartGeneration === generation && state.token) showError($("cart-error"), e.message); }
}
async function removeItem(id) {
  if (state.busy || !id) return;
  setBusy(true); clearPending(); state.cartGeneration++;
  try {
    const cart = await api(API.cart, { method: "POST", body: { dish_id: id, operation: "remove", expected_cart_version: state.cart?.version } });
    renderCart(cart); toast("Item removed. Review your updated cart before ordering.");
  } catch (e) { toast(e.message); await loadCart(); }
  finally { setBusy(false); }
}
function scrollChat() {
  const c = $("conversation"); c.scrollTop = c.scrollHeight;
}
function addUserMessage(text) {
  $("welcome").hidden = true;
  const article = node("article", "message user-message"), body = node("div", "message-body");
  body.append(node("div", "message-name", "You"), node("div", "message-text", text));
  article.append(body); $("conversation").append(article);
}
function assistantMessage() {
  const article = $("message-template").content.firstElementChild.cloneNode(true);
  const msg = {
    article, text: article.querySelector(".message-text"), details: article.querySelector(".tool-trace"),
    traceCount: article.querySelector(".trace-count"), tools: article.querySelector(".tool-list"),
    actions: article.querySelector(".message-actions"), meta: article.querySelector(".message-meta"),
    toolRows: [], hasDelta: false, hasAnswer: false
  };
  msg.text.textContent = "Thinking…"; $("conversation").append(article); scrollChat(); return msg;
}
function handleEvent(event, msg) {
  switch (event.type) {
    case "tool": {
      const row = node("div", "tool-row"), name = node("code", "", event.name || "MCP tool"), status = node("span", "tool-status", "Running");
      row.append(name, status); msg.tools.append(row); msg.toolRows.push({ row, status, name: event.name, done: false });
      msg.details.hidden = false; msg.details.open = true; msg.traceCount.textContent = msg.toolRows.length; break;
    }
    case "tool_result": {
      const match = msg.toolRows.find(x => x.name === event.name && !x.done);
      if (match) { match.done = true; match.status.textContent = event.ok ? "✓ Done" : "Failed"; match.row.classList.add(event.ok ? "success" : "failed"); }
      break;
    }
    case "delta":
      if (!msg.hasDelta) { msg.text.textContent = ""; msg.hasDelta = true; }
      msg.text.textContent += event.text || ""; break;
    case "cart":
      state.cartGeneration++; renderCart(event.cart); break;
    case "answer": {
      msg.hasAnswer = true; msg.text.textContent = event.text || "";
      speakGenie(event.text);
      const action = event.action;
      if (CONFIRM_LABELS[action]) {
        state.pendingAction = action; state.actionBox = msg.actions; msg.actions.hidden = false;
        msg.actions.append(button(CONFIRM_LABELS[action], "primary", () => sendMessage("yes")), button("No, not now", "secondary", () => sendMessage("no")));
      }
      if (event.order) updateDelivery(event.order);
      if (event.orders && state.view === "orders") renderOrders(event.orders);
      updateControls(); break;
    }
    case "done": {
      const parts = [];
      if (typeof event.tool_calls === "number") parts.push(event.tool_calls + " MCP call" + (event.tool_calls === 1 ? "" : "s"));
      if (typeof event.latency === "number") parts.push(event.latency.toFixed(1) + " s");
      if (event.usage?.source === "offline_fallback") parts.push("Local fallback");
      msg.meta.textContent = parts.join(" · "); msg.meta.hidden = !parts.length; break;
    }
    case "error": throw new Error(event.message || event.text || event.error || "The chat request failed.");
  }
  scrollChat();
}
async function consumeSSE(response, onEvent) {
  if (!response.body) throw new Error("This browser does not support streaming responses.");
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let buffer = "";
  const frame = block => {
    const data = block.split(/\r?\n/).filter(line => line.startsWith("data:")).map(line => line.slice(5).trimStart()).join("\n");
    if (data) onEvent(JSON.parse(data));
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let separator;
      while ((separator = /\r?\n\r?\n/.exec(buffer))) {
        frame(buffer.slice(0, separator.index)); buffer = buffer.slice(separator.index + separator[0].length);
      }
      if (done) { if (buffer.trim()) frame(buffer); break; }
    }
  } finally { await reader.cancel().catch(() => { }); reader.releaseLock(); }
}
async function sendMessage(value) {
  const text = String(value || "").trim();
  if (!text || state.busy || !state.token) return;
  if (text.length > 2000) { toast("Please keep the message below 2,000 characters."); return; }
  if (YES.test(text) && !state.pendingAction) {
    toast("There is no visible order awaiting approval. Review your cart first.");
    return;
  }
  stopVoiceInput();

  stopVoiceReply();
  setView("chat", false); clearPending(); $("welcome").hidden = true;
  $("message").value = ""; $("message").style.height = "";
  addUserMessage(text); const msg = assistantMessage();
  setBusy(true); const generation = state.sessionGeneration;
  try {
    const res = await fetch(API.chat, { method: "POST", headers: headerJSON(), body: JSON.stringify({ message: text }) });
    if (!res.ok) {
      const error = await responseError(res);
      if (res.status === 401) { endSession(); toast("Session expired. Please sign in again."); return; }
      throw new Error(error);
    }
    await consumeSSE(res, event => { if (generation === state.sessionGeneration) handleEvent(event, msg); });
    if (generation === state.sessionGeneration && !msg.hasAnswer) throw new Error("The response ended before Genie completed the request.");
  } catch (e) {
    if (generation === state.sessionGeneration) {
      clearPending(); msg.text.textContent = "I couldn't complete that request: " + e.message;
      msg.meta.hidden = false; msg.meta.textContent = "Please review the cart or order history before retrying.";
      await loadCart();
    }
  } finally {
    if (generation === state.sessionGeneration) { setBusy(false); scrollChat(); $("message").focus({ preventScroll: true }); }
  }
}
function renderOrders(orders) {
  const list = $("orders-list"); list.replaceChildren();
  if (!orders.length) { list.append(node("div", "empty-cart", "No orders yet. Ask Genie to place your first order.")); return; }
  for (const order of [...orders].sort((a, b) => (b.created_at || 0) - (a.created_at || 0))) {
    const card = node("article", "order-card"), top = node("div", "order-top"), info = node("div");
    info.append(node("strong", "", order.order_id || "Order"));
    if (order.created_at) info.append(node("p", "", new Date(order.created_at * 1000).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })));
    const status = node("span", "order-state" + (order.status === "CANCELLED" ? " cancelled" : ""), titleStatus(order.status));
    top.append(info, status);
    const items = node("div", "order-items", (order.items || []).map(x => x.quantity + " × " + x.dish?.name + " · " + money(x.subtotal)).join("\n"));
    const row = node("div", "order-bottom"), buttons = node("div", "order-buttons");
    buttons.append(button("Track in chat", "secondary", () => sendMessage("Track order " + order.order_id)));
    if (["PLACED", "ACCEPTED"].includes(order.status)) buttons.append(button("Cancel", "secondary", () => sendMessage("Cancel order " + order.order_id)));
    row.append(node("strong", "", money(order.total)), buttons); card.append(top, items, row); list.append(card);
    if (hasRegisteredAccount()) {

      const favoriteActions = node(
        "div",
        "favorite-actions"
      );

      for (const item of order.items || []) {

        if (!item.dish?.id) continue;

        favoriteActions.append(

          button(
            "♡ Save " + item.dish.name,
            "save-favorite",
            () => saveFavorite(item.dish.id)
          )

        );
      }

      card.append(favoriteActions);
    }
  }
  updateControls();
}
async function loadOrders(silent = false) {
  const generation = ++state.ordersGeneration;
  if (!silent) $("orders-list").replaceChildren(node("p", "muted", "Loading your orders…"));
  try {
    const data = await api(API.orders);
    if (generation !== state.ordersGeneration || !state.token) return;
    const orders = listOrders(data);
    renderOrders(orders);
    if (silent && !state.currentOrder && orders.length) {
      updateDelivery([...orders].sort((a, b) => (b.created_at || 0) - (a.created_at || 0))[0]);
    }
  } catch (e) {
    if (generation === state.ordersGeneration && state.token && !silent) $("orders-list").replaceChildren(node("p", "form-error", e.message));
  }
}
function stopPolling() {

  clearTimeout(state.pollTimer);

  state.pollTimer = null;
  state.pollGeneration++;

  if (state.trackingController) {
    state.trackingController.abort();
  }

  state.trackingController = null;
  state.trackingOrderId = null;
  state.trackingMode = null;
}


function updateDelivery(order, source = "chat") {

  if (!order?.order_id) return;

  const previous = state.currentOrder;

  // Prevent outdated responses from moving tracking backwards
  if (
    previous?.order_id === order.order_id &&
    previous.status !== order.status
  ) {

    if (
      ["DELIVERED", "CANCELLED"].includes(previous.status)
    ) return;

    if (
      order.status !== "CANCELLED" &&
      STAGES.indexOf(order.status) <
      STAGES.indexOf(previous.status)
    ) return;
  }

  state.currentOrder = order;

  $("delivery-card").hidden = false;
  $("delivery-id").textContent = order.order_id;
  $("delivery-status").textContent = titleStatus(order.status);

  const list = $("delivery-timeline");
  list.replaceChildren();

  const completed = new Set(order.timeline || []);
  const index = STAGES.indexOf(order.status);

  for (const [i, stage] of STAGES.entries()) {

    const done =
      completed.has(stage) ||
      (index >= 0 && i <= index);

    list.append(
      node(
        "li",
        done ? "complete" : "",
        titleStatus(stage)
      )
    );
  }

  if (order.status === "DELIVERED") {

    $("delivery-note").textContent = "Order delivered.";
    stopPolling();
    return;
  }

  if (order.status === "CANCELLED") {

    $("delivery-note").textContent = "Order cancelled.";
    stopPolling();
    return;
  }

  $("delivery-note").textContent =
    state.trackingMode === "poll"
      ? "Refreshing delivery status automatically."
      : "Live delivery updates enabled.";

  if (
    source === "chat" &&
    state.trackingOrderId !== order.order_id &&
    state.token
  ) {

    stopPolling();

    state.trackingOrderId = order.order_id;
    state.trackingMode = "stream";

    startOrderStream(
      order.order_id,
      state.pollGeneration
    );
  }
}


async function startOrderStream(id, generation) {

  const controller = new AbortController();

  state.trackingController = controller;

  try {

    const response = await fetch(
      API.orders + "/" + encodeURIComponent(id) + "/events",
      {
        headers: {
          Authorization: "Bearer " + state.token,
          Accept: "text/event-stream"
        },
        signal: controller.signal,
        cache: "no-store"
      }
    );

    if (response.status === 401) {

      endSession();

      toast("Your session has expired.");

      return;
    }

    if (!response.ok) {
      throw new Error("Live tracking unavailable");
    }

    await consumeSSE(response, event => {

      if (
        generation !== state.pollGeneration ||
        !state.token
      ) return;

      if (event.type === "order_update") {

        updateDelivery(event.order, "stream");
      }

      if (event.type === "error") {

        throw new Error(
          event.text || "Tracking stream interrupted"
        );
      }
    });

    // Fall back to polling if the stream ends unexpectedly
    if (
      generation === state.pollGeneration &&
      state.token &&
      !["DELIVERED", "CANCELLED"].includes(
        state.currentOrder?.status
      )
    ) {

      state.trackingController = null;
      state.trackingMode = "poll";

      schedulePoll(id, generation);
    }

  } catch (error) {

    if (
      generation !== state.pollGeneration ||
      !state.token
    ) return;

    state.trackingController = null;
    state.trackingMode = "poll";

    $("delivery-note").textContent =
      "Refreshing delivery status automatically.";

    schedulePoll(id, generation);
  }
}


function schedulePoll(id, generation) {

  state.pollTimer = setTimeout(async () => {

    if (
      generation !== state.pollGeneration ||
      !state.token
    ) return;

    try {

      const order = await api(
        API.orders + "/" + encodeURIComponent(id)
      );

      if (
        generation === state.pollGeneration &&
        state.token
      ) {

        updateDelivery(order, "poll");
      }

    } catch (error) {

      if (generation === state.pollGeneration) {

        $("delivery-note").textContent =
          "Status temporarily unavailable. Retrying...";
      }
    }

    if (
      generation === state.pollGeneration &&
      state.token
    ) {

      schedulePoll(id, generation);
    }

  }, 5000);
}
// Voice ordering

const SpeechRecognitionAPI =
  window.SpeechRecognition ||
  window.webkitSpeechRecognition;

const speechAvailable =
  "speechSynthesis" in window &&
  typeof window.SpeechSynthesisUtterance === "function";

let activeRecognition = null;

let voiceRepliesEnabled = false;


function voiceStatus(text) {

  const status = $("voice-status");

  if (status) {

    status.textContent = text;
  }
}


function refreshVoiceControls() {

  const mic = $("mic-button");

  if (mic) {

    mic.disabled =
      !SpeechRecognitionAPI ||
      state.busy ||
      !state.token;

    mic.classList.toggle(
      "listening",
      Boolean(activeRecognition)
    );

    mic.setAttribute(
      "aria-label",
      activeRecognition
        ? "Stop voice input"
        : "Start voice input"
    );
  }

  const replies = $("voice-replies");

  if (replies) {

    replies.disabled =
      !speechAvailable ||
      !state.token;

    replies.textContent =
      "Voice replies: " +
      (voiceRepliesEnabled ? "On" : "Off");

    replies.setAttribute(
      "aria-pressed",
      String(voiceRepliesEnabled)
    );
  }
}


function stopVoiceInput() {

  if (activeRecognition) {

    const recognition = activeRecognition;

    activeRecognition = null;

    try {

      recognition.abort();

    } catch (_) { }

    voiceStatus(
      "Recording stopped. Review your text before sending."
    );
  }

  refreshVoiceControls();
}


function stopVoiceReply() {

  if (speechAvailable) {

    try {

      window.speechSynthesis.cancel();

    } catch (_) { }
  }
}


function startVoiceInput() {

  if (
    !SpeechRecognitionAPI ||
    state.busy ||
    !state.token ||
    state.view !== "chat"
  ) return;

  if (activeRecognition) {

    try {

      activeRecognition.stop();

    } catch (_) {

      stopVoiceInput();
    }

    return;
  }

  stopVoiceReply();

  let recognition;

  try {

    recognition = new SpeechRecognitionAPI();

  } catch (_) {

    voiceStatus(
      "Voice input could not be initialized."
    );

    return;
  }

  activeRecognition = recognition;

  recognition.lang =
    $("voice-language")?.value || "en-IN";

  recognition.continuous = false;

  recognition.interimResults = false;

  recognition.maxAlternatives = 1;

  let transcriptReceived = false;


  recognition.onstart = () => {

    if (activeRecognition !== recognition) return;

    voiceStatus(
      "Listening... Speak your food request."
    );

    refreshVoiceControls();
  };


  recognition.onresult = event => {

    if (
      activeRecognition !== recognition ||
      state.busy ||
      !state.token ||
      state.view !== "chat"
    ) return;

    const transcript = Array.from(event.results)

      .filter(
        result => result.isFinal !== false
      )

      .map(
        result => result[0]?.transcript || ""
      )

      .join(" ")

      .trim();

    if (!transcript) return;

    transcriptReceived = true;

    const input = $("message");

    input.value = (
      input.value.trim() + " " + transcript
    ).trim().slice(0, 2000);

    input.dispatchEvent(
      new Event("input")
    );

    voiceStatus(
      "Transcript ready. Review it before sending."
    );

    input.focus();
  };


  recognition.onerror = event => {

    if (activeRecognition !== recognition) return;

    voiceStatus(
      "Voice input unavailable: " + event.error
    );
  };


  recognition.onend = () => {

    if (activeRecognition !== recognition) return;

    activeRecognition = null;

    if (
      !transcriptReceived &&
      $("voice-status")?.textContent.startsWith("Listening")
    ) {

      voiceStatus(
        "No speech captured. Please try again."
      );
    }

    refreshVoiceControls();
  };


  try {

    recognition.start();

    refreshVoiceControls();

  } catch (_) {

    activeRecognition = null;

    voiceStatus(
      "Unable to start microphone."
    );

    refreshVoiceControls();
  }
}


function speakGenie(text) {

  if (
    !voiceRepliesEnabled ||
    !speechAvailable ||
    !text ||
    !state.token
  ) return;

  try {

    stopVoiceReply();

    const message =
      new window.SpeechSynthesisUtterance(text);

    message.lang =
      /[\u0900-\u097F]/.test(text)
        ? "hi-IN"
        : "en-IN";

    message.rate = 0.95;

    message.pitch = 1;

    window.speechSynthesis.speak(message);

  } catch (_) {

    voiceStatus(
      "Speech playback is unavailable. " +
      "The response is still shown in chat."
    );
  }
}


function resetVoice() {

  stopVoiceInput();

  stopVoiceReply();

  voiceRepliesEnabled = false;

  voiceStatus(
    "Speak, review the transcript, then send."
  );

  refreshVoiceControls();
}


$("mic-button")?.addEventListener(
  "click",
  startVoiceInput
);


$("voice-replies")?.addEventListener("click", () => {

  if (!speechAvailable || !state.token) return;

  voiceRepliesEnabled = !voiceRepliesEnabled;

  if (!voiceRepliesEnabled) {

    stopVoiceReply();
  }

  refreshVoiceControls();
});


refreshVoiceControls();


if (!SpeechRecognitionAPI) {

  voiceStatus(
    "Voice input is unavailable in this browser. " +
    "You can still type your request."
  );
}
makeAllergens($("signup-allergens")); makeAllergens($("profile-allergens"));
$("login-tab").addEventListener("click", () => setAuthMode("login"));
$("signup-tab").addEventListener("click", () => setAuthMode("signup"));
$("auth-form").addEventListener("submit", authenticate);
$("demo-button").addEventListener("click", startDemo);
$("signout").addEventListener("click", endSession);
document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => setView(b.dataset.view)));
document.querySelectorAll("[data-prompt]").forEach(b => b.addEventListener("click", () => sendMessage(b.dataset.prompt)));
$("chat-form").addEventListener("submit", event => { event.preventDefault(); sendMessage($("message").value); });
$("message").addEventListener("input", () => { $("message").style.height = "auto"; $("message").style.height = Math.min($("message").scrollHeight, 120) + "px"; });
$("message").addEventListener("keydown", event => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); sendMessage($("message").value); } });
$("profile-form").addEventListener("submit", updateProfile);
$("refresh-favorites").addEventListener(
  "click",
  loadFavorites
);

$("save-display-name").addEventListener(
  "click",
  saveDisplayName
);

$("profile-name-input").addEventListener(
  "keydown",
  event => {
    if (event.key === "Enter") {

      event.preventDefault();

      saveDisplayName();
    }
  }
);
$("refresh-cart").addEventListener("click", loadCart);
$("refresh-orders").addEventListener("click", () => loadOrders());
$("review-cart").addEventListener("click", () => sendMessage("Review my cart"));
$("track-current").addEventListener("click", () => { if (state.currentOrder) sendMessage("Track order " + state.currentOrder.order_id); });
$("mobile-cart-jump")?.addEventListener("click", () => document.querySelector(".cart-panel").scrollIntoView({ block: "start", behavior: "smooth" }));
setAuthMode("login");

$("showcase-demo-button").addEventListener(
  "click",
  startDemo
);


// Password visibility

$("password-toggle").addEventListener(
  "click",
  () => {

    const password = $("auth-password");

    const visible =
      password.type === "password";

    password.type =
      visible ? "text" : "password";

    $("password-toggle").textContent =
      visible ? "Hide" : "Show";

    $("password-toggle").setAttribute(
      "aria-pressed",
      String(visible)
    );

  }
);


// Interactive background lighting

const showcase = $("auth-screen");

if (
  !window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches
) {

  showcase.addEventListener(
    "pointermove",
    event => {

      const rect =
        showcase.getBoundingClientRect();

      const x =
        ((event.clientX - rect.left) /
          rect.width) * 100;

      const y =
        ((event.clientY - rect.top) /
          rect.height) * 100;

      showcase.style.setProperty(
        "--spot-x",
        `${x}%`
      );

      showcase.style.setProperty(
        "--spot-y",
        `${y}%`
      );

    }
  );

  showcase.addEventListener(
    "pointerleave",
    () => {

      showcase.style.setProperty(
        "--spot-x",
        "50%"
      );

      showcase.style.setProperty(
        "--spot-y",
        "50%"
      );

    }
  );

}
/* Public homepage navigation */

function showPublicHome() {

  $("home-screen").hidden = false;

  $("auth-screen").hidden = true;

  $("app-shell").hidden = true;

  guestPendingPrompt = null;

  window.scrollTo(0, 0);

}


function openCustomerAuth(mode = "login", prompt) {

  $("home-screen").hidden = true;

  $("auth-screen").hidden = false;

  $("app-shell").hidden = true;

  if (prompt !== undefined) {

    guestPendingPrompt = prompt;

  }

  setAuthMode(mode);

  if (mode === "signup") {

    const city = $("home-city").value;

    if (city) {

      $("auth-form").elements.city.value =
        city;

    }

  }

  window.scrollTo(0, 0);

}


/* Sign in and signup */

$("home-signin").addEventListener(
  "click",
  () => openCustomerAuth("login", null)
);

$("home-signup").addEventListener(
  "click",
  () => openCustomerAuth("signup", null)
);


$("back-home").addEventListener(
  "click",
  () => {

    if (!state.loadingAuth) {

      showPublicHome();

    }

  }
);


/* Homepage interactive demo */

$("home-demo").addEventListener(
  "click",
  startDemo
);

document
  .querySelectorAll("[data-home-demo]")
  .forEach(button => {

    button.addEventListener(
      "click",
      () => {

        startDemo();

        handleGuestMessage(
          button.dataset.homeDemo
        );

      }
    );

  });


/* Personalised meals */

$("home-personalise").addEventListener(
  "click",
  () => openCustomerAuth("signup", null)
);


/* Order history */

$("home-history").addEventListener(
  "click",
  () => {

    openCustomerAuth(
      "login",
      "Show my order history"
    );

  }
);


/* Natural-language search */

$("home-search-form").addEventListener(
  "submit",
  event => {

    event.preventDefault();

    const query =
      $("home-query").value.trim();

    if (!query) return;

    openCustomerAuth(
      "login",
      query
    );

  }
);


$("signup-tab").addEventListener(
  "click",
  () => {

    const city = $("home-city").value;

    if (city) {

      $("auth-form").elements.city.value =
        city;

    }

  }
);
function checkPasswordMatch() {

  const password = $("auth-password").value;

  const confirm = $("confirm-password").value;

  const feedback = $("password-match-message");

  if (!confirm) {

    feedback.textContent = "";

    return;

  }

  if (password === confirm) {

    feedback.textContent = "✓ Passwords match";

    feedback.className =
      "password-feedback password-valid";

  } else {

    feedback.textContent = "Passwords do not match";

    feedback.className =
      "password-feedback password-invalid";

  }

}

$("auth-password").addEventListener(
  "input",
  checkPasswordMatch
);

$("confirm-password").addEventListener(
  "input",
  checkPasswordMatch
);


$("confirm-password-toggle").addEventListener(
  "click",
  () => {

    const input = $("confirm-password");

    const visible = input.type === "password";

    input.type = visible ? "text" : "password";

    $("confirm-password-toggle").textContent =
      visible ? "Hide" : "Show";

    $("confirm-password-toggle").setAttribute(
      "aria-pressed",
      String(visible)
    );

  }
);
// ========================================
// RESTORE USER SESSION ON REFRESH
// ========================================

async function initializeWebsite() {

  const token = getStoredToken();

  const savedView = sessionStorage.getItem(
    "twiggy_active_view"
  );

  const allowedViews = [
    "chat",
    "orders",
    "favorites",
    "profile"
  ];

  const targetView = allowedViews.includes(
    savedView
  ) ? savedView : "chat";


  // User is not logged in

  if (!token) {

    $("session-restore").hidden = true;

    showPublicHome();

    return;
  }


  // Restore the existing session

  $("home-screen").hidden = true;

  $("auth-screen").hidden = true;

  $("app-shell").hidden = true;

  $("session-restore").hidden = false;

  $("restore-message").textContent =
    "Restoring your account...";

  $("restore-retry").hidden = true;

  $("restore-signout").hidden = true;

  setAuthLoading(true);

  try {

    await openApp(token);

    if (!state.token || !state.profile) {

      throw new Error(
        "Unable to restore session"
      );

    }

    $("home-screen").hidden = true;

    $("auth-screen").hidden = true;

    $("app-shell").hidden = false;

    $("session-restore").hidden = true;

    setView(targetView);

  } catch (error) {

    console.error(
      "Session restore error:",
      error
    );

    // Invalid or expired login token

    if (!state.token) {

      $("session-restore").hidden = true;

      showPublicHome();

      return;
    }

    // Temporary loading error

    $("session-restore").hidden = false;

    $("restore-message").textContent =
      "Unable to connect. Please try again.";

    $("restore-retry").hidden = false;

    $("restore-signout").hidden = false;

  } finally {

    setAuthLoading(false);

  }

}


$("restore-retry").addEventListener(
  "click",
  initializeWebsite
);

$("restore-signout").addEventListener(
  "click",
  endSession
);
// ========================================
// ACCOUNT SECURITY
// ========================================

function resetAccountSecurityForms() {
    

$("generateRecoveryForm")?.reset();

clearRecoveryCode();
  $("changeEmailForm")?.reset();
  $("changePasswordForm")?.reset();

  document
    .querySelectorAll(".security-message")
    .forEach(message => {

      message.textContent = "";
      message.className = "security-message";

    });

  document
    .querySelectorAll("[data-password-target]")
    .forEach(button => {

      const input = $(
        button.dataset.passwordTarget
      );

      if (input) {
        input.type = "password";
      }

      button.textContent = "Show";

      button.setAttribute(
        "aria-pressed",
        "false"
      );

    });

  document
    .querySelectorAll(".security-card")
    .forEach(card => {

      card.open = false;

    });

}


function showSecurityMessage(
  elementId,
  message,
  type = "error"
) {

  const element = $(elementId);

  if (!element) return;

  element.textContent = message;

  element.className =
    `security-message ${type}`;

}


// PASSWORD VISIBILITY

document
  .querySelectorAll("[data-password-target]")
  .forEach(button => {

    button.setAttribute(
      "aria-pressed",
      "false"
    );

    button.addEventListener("click", () => {

      const input = $(
        button.dataset.passwordTarget
      );

      if (!input) return;

      const visible =
        input.type === "password";

      input.type =
        visible ? "text" : "password";

      button.textContent =
        visible ? "Hide" : "Show";

      button.setAttribute(
        "aria-pressed",
        String(visible)
      );

    });

  });


// SHARED SECURITY REQUEST

async function submitSecurityChange(
  endpoint,
  payload,
  messageId
) {

  if (
    state.busy ||
    !state.token ||
    !state.profile?.email
  ) {
    return;
  }

  const generation = state.sessionGeneration;

  const currentEmail = state.profile.email;

  const buttons = document.querySelectorAll(
    ".security-submit"
  );

  buttons.forEach(button => {
    button.disabled = true;
  });

  setBusy(true);

  showSecurityMessage(
    messageId,
    "",
    ""
  );

  try {

    const result = await api(endpoint, {

      method: "PUT",

      body: payload

    });

    if (
      generation !== state.sessionGeneration
    ) {
      return;
    }

    if (!result?.success) {

      throw new Error(
        "Unable to update account"
      );

    }

    const loginEmail =
      result.email || currentEmail;

    // Clear old session and return to login

    endSession();

    openCustomerAuth("login", null);

    $("auth-form").elements.email.value =
      loginEmail;

    toast(
      "Account updated. Please sign in again."
    );

  } catch (error) {

    if (
      generation === state.sessionGeneration
    ) {

      showSecurityMessage(
        messageId,
        error.message,
        "error"
      );

    }

  } finally {

    buttons.forEach(button => {

      button.disabled = false;

    });

    if (
      generation === state.sessionGeneration
    ) {

      setBusy(false);

    }

  }

}


// CHANGE EMAIL

$("changeEmailForm")?.addEventListener(
  "submit",

  async event => {

    event.preventDefault();

    const form = event.currentTarget;

    const newEmail =
      form.elements.new_email.value
        .trim()
        .toLowerCase();

    const currentPassword =
      form.elements.current_password.value;

    await submitSecurityChange(

      "/api/auth/change-email",

      {

        new_email: newEmail,

        current_password: currentPassword

      },

      "changeEmailMessage"

    );

  }

);


// CHANGE PASSWORD

$("changePasswordForm")?.addEventListener(
  "submit",

  async event => {

    event.preventDefault();

    const form = event.currentTarget;

    const currentPassword =
      form.elements.current_password.value;

    const newPassword =
      form.elements.new_password.value;

    const confirmPassword =
      form.elements.confirm_password.value;

    if (newPassword !== confirmPassword) {

      showSecurityMessage(

        "changePasswordMessage",

        "New passwords do not match."

      );

      return;

    }

    if (newPassword.length < 15) {

      showSecurityMessage(

        "changePasswordMessage",

        "Use at least 15 characters."

      );

      return;

    }

    await submitSecurityChange(

      "/api/auth/change-password",

      {

        current_password: currentPassword,

        new_password: newPassword,

        confirm_password: confirmPassword

      },

      "changePasswordMessage"

    );

  }

);
// ========================================
// REGISTRATION PASSWORD VALIDATION
// ========================================

function updateSignupPasswordLength() {

    const guide = $("signup-password-guide");

    if (!guide) return;

    const signup = state.authMode === "signup";

    guide.hidden = !signup;

    if (!signup) return;

    const password = $("auth-password").value;

    const length = Array.from(password).length;

    const meter = $("password-length-meter");

    const label = $("password-length-label");

    const feedback = $("password-length-feedback");

    meter.value = Math.min(length, 15);

    label.textContent =
        `${Math.min(length, 15)}/15 characters`;

    const valid = length >= 15;

    guide.classList.toggle(
        "valid",
        valid
    );

    feedback.textContent = valid

        ? "✓ Minimum password length satisfied"

        : `Enter ${15 - length} more characters.`;

}


$("auth-password").addEventListener(

    "input",

    updateSignupPasswordLength

);
// ========================================
// PASSWORD RECOVERY INTERFACE
// ========================================

const recoveryDialog =
    $("password-recovery-dialog");

let recoveryResetPending = false;


// OPEN FORGOT PASSWORD

$("forgot-password-button")
    .addEventListener("click", () => {

        if (state.loadingAuth) return;

        $("resetPasswordForm").reset();

        $("recoveryEmail").value =
            $("auth-form").elements.email.value;

        showSecurityMessage(
            "resetPasswordMessage",
            "",
            ""
        );

        recoveryDialog.showModal();

    });


// CLOSE RECOVERY DIALOG

function closeRecoveryDialog() {

    if (!recoveryResetPending) {

        recoveryDialog.close();

    }

}


$("close-recovery-dialog")
    .addEventListener(
        "click",
        closeRecoveryDialog
    );


$("back-to-signin")
    .addEventListener(
        "click",
        closeRecoveryDialog
    );


recoveryDialog.addEventListener(
    "cancel",
    event => {

        if (recoveryResetPending) {

            event.preventDefault();

        }

    }
);


recoveryDialog.addEventListener(
    "close",
    () => {

        $("resetPasswordForm").reset();

        recoveryDialog
            .querySelectorAll("[data-password-target]")
            .forEach(button => {

                $(button.dataset.passwordTarget).type =
                    "password";

                button.textContent = "Show";

                button.setAttribute(
                    "aria-pressed",
                    "false"
                );

            });

    }
);


// GENERATE RECOVERY CODE

$("generateRecoveryForm")
    .addEventListener(
        "submit",
        async event => {

            event.preventDefault();

            if (
                state.busy ||
                !state.token ||
                !state.profile?.email
            ) return;

            const generation =
                state.sessionGeneration;

            const form = event.currentTarget;

            const submit =
                form.querySelector(
                    'button[type="submit"]'
                );

            clearRecoveryCode();

            showSecurityMessage(
                "generateRecoveryMessage",
                "",
                ""
            );

            setBusy(true);

            submit.disabled = true;

            try {

                const result = await api(

                    "/api/auth/recovery-code",

                    {

                        method: "POST",

                        body: {

                            current_password:

                                form.elements
                                    .current_password
                                    .value

                        }

                    }

                );

                if (
                    generation !==
                    state.sessionGeneration
                ) return;

                if (!result?.recovery_code) {

                    throw new Error(
                        "Unable to generate recovery code"
                    );

                }

                $("recoveryCodeValue").textContent =
                    result.recovery_code;

                $("recoveryCodeExpiry").textContent =
                    "Expires: " +
                    new Date(
                        result.expires_at * 1000
                    ).toLocaleDateString("en-IN");

                $("recoveryCodeOutput").hidden =
                    false;

                form.reset();

            } catch (error) {

                if (
                    generation ===
                    state.sessionGeneration
                ) {

                    showSecurityMessage(

                        "generateRecoveryMessage",

                        error.message,

                        "error"

                    );

                }

            } finally {

                submit.disabled = false;

                if (
                    generation ===
                    state.sessionGeneration
                ) {

                    setBusy(false);

                }

            }

        }
    );


// CLEAR RECOVERY CODE FROM PAGE

function clearRecoveryCode() {

    $("recoveryCodeValue").textContent = "";

    $("recoveryCodeExpiry").textContent = "";

    $("recoveryCodeOutput").hidden = true;

}


// COPY RECOVERY CODE

$("copy-recovery-code")
    .addEventListener(
        "click",
        async () => {

            const code =
                $("recoveryCodeValue").textContent;

            if (!code) return;

            try {

                await navigator.clipboard.writeText(
                    code
                );

                toast("Recovery code copied.");

            } catch {

                toast(
                    "Select and copy the code manually."
                );

            }

        }
    );


// RESET FORGOTTEN PASSWORD

$("resetPasswordForm")
    .addEventListener(
        "submit",
        async event => {

            event.preventDefault();

            if (recoveryResetPending) return;

            const form = event.currentTarget;

            const email =
                form.elements.email.value.trim();

            const password =
                form.elements.new_password.value;

            const confirmation =
                form.elements.confirm_password.value;

            if (password !== confirmation) {

                showSecurityMessage(

                    "resetPasswordMessage",

                    "Passwords do not match.",

                    "error"

                );

                return;

            }

            recoveryResetPending = true;

            $("reset-password-submit").disabled =
                true;

            $("close-recovery-dialog").disabled =
                true;

            $("back-to-signin").disabled =
                true;

            try {

                const result = await api(

                    "/api/auth/reset-password",

                    {

                        method: "POST",

                        auth: false,

                        body: {

                            email,

                            recovery_code:

                                form.elements
                                    .recovery_code
                                    .value,

                            new_password: password,

                            confirm_password:

                                confirmation

                        }

                    }

                );

                if (!result?.success) {

                    throw new Error(
                        "Unable to reset password"
                    );

                }

                recoveryDialog.close();

                openCustomerAuth("login", null);

                $("auth-form").elements.email.value =
                    email;

                $("auth-form").elements.password.value =
                    "";

                toast(
                    "Password reset. Please sign in."
                );

            } catch (error) {

                showSecurityMessage(

                    "resetPasswordMessage",

                    error.message,

                    "error"

                );

            } finally {

                recoveryResetPending = false;

                $("reset-password-submit").disabled =
                    false;

                $("close-recovery-dialog").disabled =
                    false;

                $("back-to-signin").disabled =
                    false;

            }

        }
    );

initializeWebsite();