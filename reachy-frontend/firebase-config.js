import { initializeApp } from "firebase/app";
import { getFirestore } from "firebase/firestore";

const firebaseConfig = {
  projectId: "reachy-mini-cloud",
  appId: "1:30875916605:web:a8197851227936606bcd54",
  storageBucket: "reachy-mini-cloud.firebasestorage.app",
  apiKey: "AIzaSyCFmD0LfHHyZNNEfFEQRLnHYMbfI92Ic1c",
  authDomain: "reachy-mini-cloud.firebaseapp.com",
  messagingSenderId: "30875916605",
  projectNumber: "30875916605"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const db = getFirestore(app);

export { db };
