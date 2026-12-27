"use client";
import type { Auth, User } from "firebase/auth";
import { useSyncExternalStore } from "react";
import { getFirebaseAuth } from "@/lib/firebase/client";
import { safeReturnPath } from "./redirect";
import { withTimeout } from "@/lib/timeout";
import { ApiError } from "@/lib/api/client";
import { loadLearner, type LearnerProfile } from "./api";
import { isAttributionEnabled, resetAttributionOnAuthChange, syncAttribution } from "@/lib/analytics/client";

interface Identity { uid: string; email: string | null }
export interface Session {
  status: "loading" | "signed_out" | "ready" | "error";
  user: Identity | null;
  profile: LearnerProfile | null;
  error?: unknown;
  generation: number;
  retrying?: boolean;
}
const initial: Session = { status: "loading", user: null, profile: null, generation: 0 };
let state = initial;
const listeners = new Set<() => void>();
let started = false;
let observing = false;
let epoch = 0;
let action = false;
let job: { uid: string; promise: Promise<void>; controller: AbortController } | undefined;
function publish(next: Session) { state = next; listeners.forEach((listener) => listener()); }
function clear(status: Session["status"] = "signed_out", error?: unknown) {
  const hadUser = Boolean(state.user?.uid);
  epoch++;
  job?.controller.abort();
  job = undefined;
  resetAttributionOnAuthChange(status === "signed_out" && hadUser);
  publish({ status, user: null, profile: null, generation: epoch, error });
}
async function resolveUser(user: User, name?: string): Promise<void> {
  if (job?.uid === user.uid) return job.promise;
  job?.controller.abort();
  const controller = new AbortController();
  const previous=state.user?.uid;
  const current = ++epoch;
  const identity = { uid: user.uid, email: user.email };
  publish({ status: "loading", user: identity, profile: null, generation: current });
  const promise = (async () => {
    try {
      const drafts=await import("@/features/reading/exam/draft-storage");
      controller.signal.throwIfAborted();
      if(previous && previous!==user.uid){await drafts.clearDraftOwner(previous);resetAttributionOnAuthChange(true);}
      controller.signal.throwIfAborted();
      drafts.allowDraftOwner(user.uid);
      const profile = await loadLearner(name ?? user.displayName, user.uid, {
        signal: controller.signal,
        onRetry: () => { if (epoch === current) publish({ ...state, retrying: true }); },
      });
      if (epoch === current) {
        publish({ status: "ready", user: identity, profile, generation: current });
        if (isAttributionEnabled()) {
          void user.getIdToken().then((token) => syncAttribution(token, user.uid)).catch(() => {});
        }
      }
    } catch (error) {
      if (epoch === current) publish({ status: "error", user: error instanceof ApiError && error.status === 401 ? null : identity, profile: null, error, generation: current });
      throw error;
    } finally { if (epoch === current) job = undefined; }
  })();
  job = { uid: user.uid, promise, controller };
  return promise;
}
async function observeFirebase(auth: Auth) {
  if (observing) return;
  const { onAuthStateChanged } = await import("firebase/auth");
  if (observing) return;
  observing = true;
  onAuthStateChanged(auth, (user) => {
    if (action) {
      if (job && job.uid !== user?.uid) {
        const previous = state.user?.uid;
        clear(user ? "loading" : "signed_out");
        if (previous) void import("@/features/reading/exam/draft-storage").then(m => m.clearDraftOwner(previous)).catch(() => {});
      }
      return;
    }
    if (!user) {
      const previous=state.user?.uid;
      clear();
      if(previous)void import("@/features/reading/exam/draft-storage").then(m=>m.clearDraftOwner(previous)).catch(()=>{});
      return;
    }
    if (state.status === "ready" && state.user?.uid === user.uid) return;
    void resolveUser(user).catch(() => {}); // A terminal error is published by resolveUser.
  }, (error) => clear("error", error));
}
async function start() {
  if (started) return;
  started = true;
  try {
    const auth=await getFirebaseAuth();
    let destination:string|null=null;
    try { destination=sessionStorage.getItem("alua:auth:return");sessionStorage.removeItem("alua:auth:return"); } catch {}
    if(destination){
      const sdk=await import("firebase/auth");
      const redirected=await sdk.getRedirectResult(auth);
      if(redirected?.user)await resolveUser(redirected.user);
      if(auth.currentUser){if(state.status!=="ready"||state.user?.uid!==auth.currentUser.uid)await resolveUser(auth.currentUser);window.location.replace(safeReturnPath(destination));return;}
      throw {code:"auth/redirect-incomplete"};
    }
    await observeFirebase(auth);
  }
  catch (error) {
    started = false;
    // resolveUser already published an owned terminal error; retain its Firebase identity.
    if (!(error instanceof DOMException && error.name === "AbortError") && !(state.status === "error" && state.error === error)) clear("error", error);
  }
}
function subscribe(listener: () => void) {
  listeners.add(listener);
  void start();
  return () => { listeners.delete(listener); };
}
export function useSession() { return useSyncExternalStore(subscribe, () => state, () => initial); }

export async function authenticate(mode: "login" | "register", email: string, password: string, name: string) {
  if (action) throw new ApiError(409, "auth_busy");
  action = true;
  try {
    const auth = await getFirebaseAuth();
    await observeFirebase(auth);
    const sdk = await import("firebase/auth");
    let user: User;
    if (mode === "register" && auth.currentUser) {
      // A partial signup is completed with the same Firebase identity, never create again.
      if (auth.currentUser.email?.toLowerCase() !== email.trim().toLowerCase()) {
        throw new ApiError(409, "different_account");
      }
      user = auth.currentUser;
    } else {
      const result = await withTimeout(mode === "register"
        ? sdk.createUserWithEmailAndPassword(auth, email.trim(), password)
        : sdk.signInWithEmailAndPassword(auth, email.trim(), password));
      user = result.user;
    }
    if (mode === "register" && name.trim()) {
      try { await withTimeout(sdk.updateProfile(user, { displayName: name.trim() })); }
      catch { /* Metadata outage must not repeat account creation; backend still receives name. */ }
    }
    await resolveUser(user, mode === "register" ? name : undefined);
  } finally { action = false; }
}
// Restored from the Nov 3 production build; prepare before the popup click.
export async function prepareGoogleAuth(mode: "sign-in" | "link" = "sign-in", destination = "/") {
  const [auth, sdk] = await Promise.all([getFirebaseAuth(), import("firebase/auth")]);
  await observeFirebase(auth);
  return async () => {
    if (action) throw new ApiError(409, "auth_busy");
    action = true;
    try {
      const provider = new sdk.GoogleAuthProvider();
      provider.setCustomParameters({ prompt: "select_account" });
      const current = auth.currentUser;
      if (mode === "link" && (!current || state.status !== "ready" || state.user?.uid !== current.uid)) throw new ApiError(401, "sign_in_required");
      const redirect = async () => {
        sessionStorage.setItem("alua:auth:return",safeReturnPath(destination));
        try { await sdk.signInWithRedirect(auth,provider); }
        catch(error){sessionStorage.removeItem("alua:auth:return");throw error;}
      };
      if(mode==="sign-in"&&/Instagram|FBAN|FBAV|Threads|; wv\)/i.test(navigator.userAgent)){await redirect();return;}
      let credential;
      try { credential=await (mode === "link" && current ? sdk.linkWithPopup(current, provider) : sdk.signInWithPopup(auth, provider)); }
      catch(error){const code=error&&typeof error==="object"&&"code" in error?error.code:"";
        if(mode==="sign-in"&&["auth/popup-blocked","auth/operation-not-supported-in-this-environment"].includes(String(code))){await redirect();return;}
        throw error;
      }
      const {user}=credential;
      if (auth.currentUser?.uid !== user.uid) throw new ApiError(401, "session_changed");
      await resolveUser(user, user.displayName?.replace(/[\x00-\x1f]/g, "").trim().slice(0, 80));
      if (auth.currentUser?.uid !== user.uid || state.status !== "ready" || state.user?.uid !== user.uid) {
        const error = new ApiError(401, "session_changed"); clear("error", error); throw error;
      }
    } finally { action = false; }
  };
}
export async function retrySession() {
  const auth = await getFirebaseAuth();
  await observeFirebase(auth);
  if (!auth.currentUser) { clear(); return; }
  await resolveUser(auth.currentUser);
}
export async function logout() {
  if (action) throw new ApiError(409, "auth_busy");
  action = true;
  const previous=state.user?.uid;
  clear(); // Immediately unmount private UI and invalidate late profile/catalog responses.
  try {
    let cleanupError:unknown;
    if(previous)try{await (await import("@/features/reading/exam/draft-storage")).clearDraftOwner(previous)}catch(error){cleanupError=error}
    const auth = await getFirebaseAuth();
    const { signOut } = await import("firebase/auth");
    await withTimeout(signOut(auth));
    if(cleanupError)throw new ApiError(0,"draft_cleanup_failed");
  } catch (error) { clear("error", error); throw error; }
  finally { action = false; }
}

/** Invalidate the exact rejected session without clearing unrelated user state. */
export function rejectSession(generation: number) {
  if (state.generation === generation) clear("error", new ApiError(401, "session_expired"));
}
