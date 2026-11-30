// Firebase Auth (Google + email/password) for ITC Rakshak. The server verifies every ID token.
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";
import {
  getAuth, onAuthStateChanged, GoogleAuthProvider, signInWithPopup, signInWithEmailAndPassword,
  createUserWithEmailAndPassword, sendPasswordResetEmail, signOut, setPersistence,
  browserLocalPersistence, browserSessionPersistence, updateProfile,
} from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";

const cfg = await (await fetch("/static/firebase-config.json")).json();
export const auth = getAuth(initializeApp(cfg));

let firstState;
const ready = new Promise((res) => { firstState = res; });
onAuthStateChanged(auth, (u) => firstState(u));
export const currentUser = () => ready.then(() => auth.currentUser);

export async function authFetch(url, opts = {}) {
  const u = auth.currentUser;
  const headers = new Headers(opts.headers || {});
  if (u) headers.set("Authorization", "Bearer " + (await u.getIdToken()));
  return fetch(url, { ...opts, headers });
}

const friendly = {
  "auth/invalid-credential": "That email and password don't match an account.",
  "auth/wrong-password": "That email and password don't match an account.",
  "auth/user-not-found": "No account uses that email. Create one instead.",
  "auth/email-already-in-use": "An account already uses that email. Sign in instead.",
  "auth/weak-password": "Use at least 6 characters for the password.",
  "auth/invalid-email": "That doesn't look like an email address.",
  "auth/popup-closed-by-user": "The Google window was closed before signing in.",
  "auth/operation-not-allowed": "Google sign-in isn't switched on for this project yet. Use email for now.",
  "auth/configuration-not-found": "Google sign-in isn't switched on for this project yet. Use email for now.",
  "auth/too-many-requests": "Too many attempts. Wait a minute and try again.",
  "auth/network-request-failed": "No connection to Google. Check your network.",
};
export const explain = (e) => friendly[e?.code] || "Something went wrong signing in. Try again.";

export async function withGoogle(remember) {
  await setPersistence(auth, remember ? browserLocalPersistence : browserSessionPersistence);
  return signInWithPopup(auth, new GoogleAuthProvider());
}
export async function withEmail(email, password, remember) {
  await setPersistence(auth, remember ? browserLocalPersistence : browserSessionPersistence);
  return signInWithEmailAndPassword(auth, email, password);
}
export async function createAccount(name, email, password) {
  await setPersistence(auth, browserLocalPersistence);
  const cred = await createUserWithEmailAndPassword(auth, email, password);
  if (name) await updateProfile(cred.user, { displayName: name });
  return cred;
}
export const resetPassword = (email) => sendPasswordResetEmail(auth, email);
export const logOut = () => signOut(auth);
