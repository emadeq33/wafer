// Favourite products and basket on every device: a name and a password through Firebase (Google), one small record per person.
// The password goes only to Firebase; this site never stores it. Firebase is downloaded only when a person opens the account
// window or was already signed in on this device, so a visitor who never signs in sends nothing to Google.
// These config values are public by design; what protects the data is the Firestore rule that lets each person read,
// write and delete only their own record.
const CONFIG = {
  apiKey: 'AIzaSyAJwjVp9njuE6BRiEgES2sPRa7E78vuhNc',
  authDomain: 'wafer-d738a.firebaseapp.com',
  projectId: 'wafer-d738a',
  storageBucket: 'wafer-d738a.firebasestorage.app',
  messagingSenderId: '358551546727',
  appId: '1:358551546727:web:58f11e5b6401947ad4ddc2'
}; // no measurementId: no Google Analytics on this site

const cloud = window.cloud = { ready: false, user: null, init };
let starting = null;

function init() {
  starting = starting || start().catch(e => { starting = null; throw e; }); // a failed download can be retried
  return starting;
}

async function start() {
  const V = 'https://www.gstatic.com/firebasejs/10.12.2/';
  const [{ initializeApp }, { getAuth, onAuthStateChanged, signInWithEmailAndPassword, createUserWithEmailAndPassword, updateProfile, signOut, deleteUser },
    { getFirestore, doc, getDoc, setDoc, deleteDoc }] = await Promise.all(['firebase-app.js', 'firebase-auth.js', 'firebase-firestore.js'].map(f => import(V + f)));
  const app = initializeApp(CONFIG), auth = getAuth(app), db = getFirestore(app);
  // Firebase signs in with an email: the name becomes a fixed address (a hash, so any Arabic name works, any case).
  const email = async name => {
    const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(name.trim().toLowerCase()));
    return [...new Uint8Array(h)].slice(0, 20).map(b => b.toString(16).padStart(2, '0')).join('') + '@wafer.app';
  };
  const mineDoc = () => doc(db, 'users', auth.currentUser.uid);
  cloud.login = async (name, pass, create) => {
    if (create) {
      const c = await createUserWithEmailAndPassword(auth, await email(name), pass);
      await updateProfile(c.user, { displayName: name.trim() });
    } else await signInWithEmailAndPassword(auth, await email(name), pass);
  };
  // part: {mine: [...]} or {basket: [...]}; merge keeps the other part of the record.
  cloud.save = part => auth.currentUser && setDoc(mineDoc(), part, { merge: true });
  cloud.logout = () => signOut(auth);
  // Deletes the saved lists, then the account itself (Firebase asks for a recent sign-in: error auth/requires-recent-login).
  cloud.remove = async () => { await deleteDoc(mineDoc()); await deleteUser(auth.currentUser); };
  onAuthStateChanged(auth, async u => {
    cloud.user = u;
    try { localStorage.setItem('wafer-acct', u ? '1' : ''); } catch (e) { /* private mode */ }
    let data = {};
    if (u) try { data = (await getDoc(mineDoc())).data() || {}; } catch (e) { /* offline: keep this device's lists */ }
    cloud.last = [u ? u.displayName || '' : null, data]; // app.js may load after this: it reads cloud.last
    window.onCloud && window.onCloud(...cloud.last);
  });
  cloud.ready = true;
}

// Someone who signed in here before gets their session back without clicking anything.
try { if (localStorage.getItem('wafer-acct') === '1') init(); } catch (e) { /* private mode */ }
