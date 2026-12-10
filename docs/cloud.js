// Favourite products on every device: a name and a password through Firebase (Google), one small record per person.
// The password goes only to Firebase; this site never stores it. Until CONFIG is filled in, favourites stay on this device.
// Paste the project's firebaseConfig here (Project settings → Your apps → Web app). These values are public by design;
// what protects the data is the Firestore rule that lets each person read and write only their own record.
const CONFIG = {
  apiKey: 'AIzaSyAJwjVp9njuE6BRiEgES2sPRa7E78vuhNc',
  authDomain: 'wafer-d738a.firebaseapp.com',
  projectId: 'wafer-d738a',
  storageBucket: 'wafer-d738a.firebasestorage.app',
  messagingSenderId: '358551546727',
  appId: '1:358551546727:web:58f11e5b6401947ad4ddc2'
}; // no measurementId: no Google Analytics on this site

const cloud = window.cloud = { ready: false, user: null };
if (CONFIG) {
  // Loaded only when the account is set up, so visitors do not download Firebase for nothing.
  const V = 'https://www.gstatic.com/firebasejs/10.12.2/';
  const [{ initializeApp }, { getAuth, onAuthStateChanged, signInWithEmailAndPassword, createUserWithEmailAndPassword, updateProfile, signOut },
    { getFirestore, doc, getDoc, setDoc }] = await Promise.all(['firebase-app.js', 'firebase-auth.js', 'firebase-firestore.js'].map(f => import(V + f)));
  const app = initializeApp(CONFIG), auth = getAuth(app), db = getFirestore(app);
  // Firebase signs in with an email: the name becomes a fixed address (a hash, so any Arabic name works, any case).
  const email = async name => {
    const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(name.trim().toLowerCase()));
    return [...new Uint8Array(h)].slice(0, 20).map(b => b.toString(16).padStart(2, '0')).join('') + '@wafer.app';
  };
  const mineDoc = () => doc(db, 'users', auth.currentUser.uid);
  cloud.ready = true;
  cloud.login = async (name, pass, create) => {
    if (create) {
      const c = await createUserWithEmailAndPassword(auth, await email(name), pass);
      await updateProfile(c.user, { displayName: name.trim() });
    } else await signInWithEmailAndPassword(auth, await email(name), pass);
  };
  // part: {mine: [...]} or {basket: [...]}; merge keeps the other part of the record.
  cloud.save = part => auth.currentUser && setDoc(mineDoc(), part, { merge: true });
  cloud.logout = () => signOut(auth);
  onAuthStateChanged(auth, async u => {
    cloud.user = u;
    let data = {};
    if (u) try { data = (await getDoc(mineDoc())).data() || {}; } catch (e) { /* offline: keep this device's lists */ }
    cloud.last = [u ? u.displayName || '' : null, data]; // app.js may load after this: it reads cloud.last
    window.onCloud && window.onCloud(...cloud.last);
  });
}
