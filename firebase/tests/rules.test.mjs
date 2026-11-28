// Firestore security rules tests (US-303). Run: npm run test:rules
// Needs Java 21+ (the emulator is a Java program). Each test is one allowed or denied case.

import { readFileSync } from 'node:fs';
import { after, before, beforeEach, describe, test } from 'node:test';
import {
  assertFails,
  assertSucceeds,
  initializeTestEnvironment,
} from '@firebase/rules-unit-testing';
import {
  addDoc, collection, deleteDoc, doc, getDoc, getDocs, orderBy, query,
  serverTimestamp, setDoc, updateDoc, where,
} from 'firebase/firestore';

let env;

// Signed-in users. Brokers/underwriters carry the custom claim; borrowers have none.
const borrower = () => env.authenticatedContext('aoife', { email: 'aoife@example.com' }).firestore();
const otherBorrower = () => env.authenticatedContext('sean', { email: 'sean@example.com' }).firestore();
const broker = () => env.authenticatedContext('ciaran', { email: 'ciaran@example.com', role: 'broker' }).firestore();
const otherBroker = () => env.authenticatedContext('brokerx', { email: 'x@example.com', role: 'broker' }).firestore();
const underwriter = () => env.authenticatedContext('rachel', { email: 'rachel@example.com', role: 'underwriter' }).firestore();
const anonymous = () => env.unauthenticatedContext().firestore();

before(async () => {
  env = await initializeTestEnvironment({
    projectId: 'demo-al-group11',
    firestore: { rules: readFileSync('firestore.rules', 'utf8') },
  });
});

after(async () => { await env.cleanup(); });

beforeEach(async () => {
  await env.clearFirestore();
  // Seed with rules switched off (as the backend's Admin SDK would write).
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    await setDoc(doc(db, 'applications/AL-2026-0001'), {
      borrowerId: 'aoife', brokerId: 'ciaran', status: 'applied', updatedAt: new Date(),
    });
    await setDoc(doc(db, 'applications/AL-2026-0002'), {
      borrowerId: 'sean', brokerId: 'brokerx', status: 'applied', updatedAt: new Date(),
    });
    await setDoc(doc(db, 'users/aoife'), {
      uid: 'aoife', email: 'aoife@example.com', displayName: 'Aoife', role: 'borrower', createdAt: new Date(),
    });
    // Sprint 3 collections (US-141/255, US-151, US-161, US-162)
    await setDoc(doc(db, 'applications/AL-2026-0001/messages/m1'), {
      senderId: 'ciaran', senderRole: 'broker', text: 'Hi Aoife', sentAt: new Date(),
    });
    await setDoc(doc(db, 'payments/p1'), {
      applicationId: 'AL-2026-0001', borrowerId: 'aoife', amount: 100, currency: 'eur',
      stripePaymentIntentId: 'pi_test_1', status: 'succeeded', createdAt: new Date(),
    });
    await setDoc(doc(db, 'supportRequests/s1'), {
      borrowerId: 'aoife', category: 'payment', description: 'Help', status: 'open', createdAt: new Date(),
    });
    await setDoc(doc(db, 'reviews/r1'), { borrowerId: 'aoife', rating: 4, createdAt: new Date() });
  });
});

describe('applications: read', () => {
  test('anonymous cannot read', () => assertFails(getDoc(doc(anonymous(), 'applications/AL-2026-0001'))));
  test('borrower reads own', () => assertSucceeds(getDoc(doc(borrower(), 'applications/AL-2026-0001'))));
  test('borrower cannot read another borrower', () => assertFails(getDoc(doc(borrower(), 'applications/AL-2026-0002'))));
  test('broker reads assigned', () => assertSucceeds(getDoc(doc(broker(), 'applications/AL-2026-0001'))));
  test('broker cannot read unassigned', () => assertFails(getDoc(doc(broker(), 'applications/AL-2026-0002'))));
  test('underwriter reads any', () => assertSucceeds(getDoc(doc(underwriter(), 'applications/AL-2026-0002'))));

  test('broker pipeline query WITH brokerId filter works', () =>
    assertSucceeds(getDocs(query(collection(broker(), 'applications'),
      where('brokerId', '==', 'ciaran'), orderBy('updatedAt', 'desc')))));
  test('broker query WITHOUT filter is rejected', () =>
    assertFails(getDocs(collection(broker(), 'applications'))));
  test('underwriter can list all', () =>
    assertSucceeds(getDocs(query(collection(underwriter(), 'applications'), orderBy('updatedAt', 'desc')))));
  test('borrower list query with own filter works', () =>
    assertSucceeds(getDocs(query(collection(borrower(), 'applications'), where('borrowerId', '==', 'aoife')))));
});

describe('applications: no client writes (backend only)', () => {
  test('borrower cannot create', () =>
    assertFails(setDoc(doc(borrower(), 'applications/AL-2026-0003'), { borrowerId: 'aoife', status: 'applied' })));
  test('borrower cannot change own status', () =>
    assertFails(updateDoc(doc(borrower(), 'applications/AL-2026-0001'), { status: 'funded' })));
  test('underwriter cannot change status directly', () =>
    assertFails(updateDoc(doc(underwriter(), 'applications/AL-2026-0001'), { status: 'underwriter_approved' })));
});

describe('users', () => {
  const profile = (overrides = {}) => ({
    uid: 'newbie', email: 'newbie@example.com', displayName: 'New', role: 'borrower',
    createdAt: serverTimestamp(), ...overrides,
  });
  const newbie = (claims = {}) =>
    env.authenticatedContext('newbie', { email: 'newbie@example.com', ...claims }).firestore();

  test('borrower creates own profile', () => assertSucceeds(setDoc(doc(newbie(), 'users/newbie'), profile())));
  test('cannot register as underwriter', () =>
    assertFails(setDoc(doc(newbie(), 'users/newbie'), profile({ role: 'underwriter' }))));
  test('cannot create a profile for someone else', () =>
    assertFails(setDoc(doc(newbie(), 'users/other'), profile({ uid: 'other' }))));
  test('cannot add extra fields', () =>
    assertFails(setDoc(doc(newbie(), 'users/newbie'), profile({ isAdmin: true }))));
  // The exact map the mobile RegisterScreen sends today (uid, email, role only).
  test('mobile register payload without displayName/createdAt is rejected', () =>
    assertFails(setDoc(doc(newbie(), 'users/newbie'),
      { uid: 'newbie', email: 'newbie@example.com', role: 'borrower' })));
  test('createdAt from the phone clock instead of serverTimestamp is rejected', () =>
    assertFails(setDoc(doc(newbie(), 'users/newbie'), profile({ createdAt: new Date() }))));
  test('email different from the sign-in token is rejected', () =>
    assertFails(setDoc(doc(newbie(), 'users/newbie'), profile({ email: 'Newbie@Example.com' }))));
  test('cannot change own role later', () =>
    assertFails(updateDoc(doc(borrower(), 'users/aoife'), { role: 'underwriter' })));
  test('can change own display name', () =>
    assertSucceeds(updateDoc(doc(borrower(), 'users/aoife'), { displayName: 'Aoife B.' })));
  test('cannot read another user profile', () => assertFails(getDoc(doc(otherBorrower(), 'users/aoife'))));
  test('underwriter can read profiles', () => assertSucceeds(getDoc(doc(underwriter(), 'users/aoife'))));
});

describe('messages (subcollection of an application, US-141/255)', () => {
  const thread = (db, app = 'AL-2026-0001') => collection(db, `applications/${app}/messages`);
  const msg = (overrides = {}) => ({
    senderId: 'aoife', senderRole: 'borrower', text: 'Hello', sentAt: serverTimestamp(), ...overrides,
  });
  // allowed
  test('borrower writes on own application', () => assertSucceeds(addDoc(thread(borrower()), msg())));
  test('borrower reads own thread', () => assertSucceeds(getDocs(thread(borrower()))));
  test('assigned broker can read thread', () => assertSucceeds(getDocs(thread(broker()))));
  test('assigned broker can write', () =>
    assertSucceeds(addDoc(thread(broker()), msg({ senderId: 'ciaran', senderRole: 'broker' }))));
  test('underwriter can read any thread', () => assertSucceeds(getDocs(thread(underwriter(), 'AL-2026-0002'))));
  test('underwriter can write', () =>
    assertSucceeds(addDoc(thread(underwriter()), msg({ senderId: 'rachel', senderRole: 'underwriter' }))));
  // denied: wrong person
  test('anonymous cannot read', () => assertFails(getDocs(thread(anonymous()))));
  test('other borrower cannot read thread', () => assertFails(getDocs(thread(otherBorrower()))));
  test('borrower cannot write on another application', () =>
    assertFails(addDoc(thread(borrower(), 'AL-2026-0002'), msg())));
  test('other broker cannot read thread', () => assertFails(getDocs(thread(otherBroker()))));
  test('other broker cannot write', () =>
    assertFails(addDoc(thread(otherBroker()), msg({ senderId: 'brokerx', senderRole: 'broker' }))));
  test('no thread on an application that does not exist', () =>
    assertFails(addDoc(thread(underwriter(), 'AL-2026-9999'), msg({ senderId: 'rachel', senderRole: 'underwriter' }))));
  // denied: bad message
  test('cannot pretend to be someone else', () => assertFails(addDoc(thread(borrower()), msg({ senderId: 'ciaran' }))));
  test('senderRole must match the token role', () => assertFails(addDoc(thread(borrower()), msg({ senderRole: 'underwriter' }))));
  test('empty text rejected', () => assertFails(addDoc(thread(borrower()), msg({ text: '' }))));
  test('text over 2000 chars rejected', () => assertFails(addDoc(thread(borrower()), msg({ text: 'x'.repeat(2001) }))));
  test('sentAt from the phone clock rejected', () => assertFails(addDoc(thread(borrower()), msg({ sentAt: new Date() }))));
  test('extra fields rejected', () => assertFails(addDoc(thread(borrower()), msg({ readBy: [] }))));
  // denied: no edits or deletes, not even by the sender or an underwriter
  test('sender cannot edit a message', () =>
    assertFails(updateDoc(doc(broker(), 'applications/AL-2026-0001/messages/m1'), { text: 'edited' })));
  test('underwriter cannot delete a message', () =>
    assertFails(deleteDoc(doc(underwriter(), 'applications/AL-2026-0001/messages/m1'))));
  // US-304: access follows the broker assignment
  test('after reassignment the old broker loses the thread, the new one gets it', async () => {
    await env.withSecurityRulesDisabled((ctx) =>
      updateDoc(doc(ctx.firestore(), 'applications/AL-2026-0001'), { brokerId: 'brokerx' }));
    await assertFails(getDocs(thread(broker())));
    await assertSucceeds(getDocs(thread(otherBroker())));
  });
});

describe('backend-only collections', () => {
  test('client cannot write valuations', () =>
    assertFails(setDoc(doc(borrower(), 'valuations/v1'), { requestedBy: 'aoife', estimate: 1 })));
  test('client cannot write payments', () =>
    assertFails(setDoc(doc(borrower(), 'payments/p1'), { borrowerId: 'aoife', status: 'paid' })));
  test('client cannot touch counters', () =>
    assertFails(getDoc(doc(underwriter(), 'counters/applications-2026'))));
});

describe('payments (US-151): clients read-only, backend writes)', () => {
  test('borrower reads own payment', () => assertSucceeds(getDoc(doc(borrower(), 'payments/p1'))));
  test('borrower lists own payments with a filter', () =>
    assertSucceeds(getDocs(query(collection(borrower(), 'payments'), where('borrowerId', '==', 'aoife')))));
  test('underwriter reads any payment', () => assertSucceeds(getDoc(doc(underwriter(), 'payments/p1'))));
  test('other borrower cannot read it', () => assertFails(getDoc(doc(otherBorrower(), 'payments/p1'))));
  test('anonymous cannot read', () => assertFails(getDoc(doc(anonymous(), 'payments/p1'))));
  test('borrower cannot list payments without a filter', () =>
    assertFails(getDocs(collection(borrower(), 'payments'))));
  test('borrower cannot mark own payment succeeded', () =>
    assertFails(updateDoc(doc(borrower(), 'payments/p1'), { status: 'refunded' })));
  test('underwriter cannot write payments', () =>
    assertFails(setDoc(doc(underwriter(), 'payments/p2'), { borrowerId: 'aoife', status: 'succeeded' })));
  test('nobody can delete a payment', () => assertFails(deleteDoc(doc(underwriter(), 'payments/p1'))));
});

describe('support requests (US-161)', () => {
  const req = (overrides = {}) => ({
    borrowerId: 'aoife', category: 'my_application', description: 'Where is my offer?',
    status: 'open', createdAt: serverTimestamp(), ...overrides,
  });
  const col = (db) => collection(db, 'supportRequests');
  // allowed
  test('borrower creates own request', () => assertSucceeds(addDoc(col(borrower()), req())));
  test('borrower links own application', () =>
    assertSucceeds(addDoc(col(borrower()), req({ applicationId: 'AL-2026-0001' }))));
  test('borrower reads own request', () => assertSucceeds(getDoc(doc(borrower(), 'supportRequests/s1'))));
  test('borrower lists own requests with a filter', () =>
    assertSucceeds(getDocs(query(col(borrower()), where('borrowerId', '==', 'aoife')))));
  test('broker reads requests', () => assertSucceeds(getDocs(col(broker()))));
  test('underwriter reads requests', () => assertSucceeds(getDoc(doc(underwriter(), 'supportRequests/s1'))));
  // denied
  test('other borrower cannot read it', () => assertFails(getDoc(doc(otherBorrower(), 'supportRequests/s1'))));
  test('borrower cannot list all requests', () => assertFails(getDocs(col(borrower()))));
  test('cannot create for someone else', () => assertFails(addDoc(col(borrower()), req({ borrowerId: 'sean' }))));
  test("cannot link another borrower's application", () =>
    assertFails(addDoc(col(borrower()), req({ applicationId: 'AL-2026-0002' }))));
  test('unknown category rejected', () => assertFails(addDoc(col(borrower()), req({ category: 'complaint' }))));
  test('status must start as open', () => assertFails(addDoc(col(borrower()), req({ status: 'resolved' }))));
  test('empty description rejected', () => assertFails(addDoc(col(borrower()), req({ description: '' }))));
  test('createdAt from the phone clock rejected', () => assertFails(addDoc(col(borrower()), req({ createdAt: new Date() }))));
  test('staff cannot create one', () => assertFails(addDoc(col(broker()), req({ borrowerId: 'ciaran' }))));
  test('no edits (even own)', () => assertFails(updateDoc(doc(borrower(), 'supportRequests/s1'), { status: 'closed' })));
  test('no deletes', () => assertFails(deleteDoc(doc(underwriter(), 'supportRequests/s1'))));
});

describe('reviews (US-162)', () => {
  const review = (overrides = {}) => ({ borrowerId: 'aoife', rating: 5, createdAt: serverTimestamp(), ...overrides });
  const col = (db) => collection(db, 'reviews');
  // allowed
  test('rating 5 accepted', () => assertSucceeds(addDoc(col(borrower()), review())));
  test('rating 1 with a comment accepted', () =>
    assertSucceeds(addDoc(col(borrower()), review({ rating: 1, comment: 'Slow.' }))));
  test('borrower reads own review', () => assertSucceeds(getDoc(doc(borrower(), 'reviews/r1'))));
  test('broker reads reviews (staff)', () => assertSucceeds(getDocs(col(broker()))));
  test('underwriter reads reviews', () => assertSucceeds(getDoc(doc(underwriter(), 'reviews/r1'))));
  // denied
  test('rating 6 rejected', () => assertFails(addDoc(col(borrower()), review({ rating: 6 }))));
  test('rating 0 rejected', () => assertFails(addDoc(col(borrower()), review({ rating: 0 }))));
  test('rating 4.5 rejected', () => assertFails(addDoc(col(borrower()), review({ rating: 4.5 }))));
  test('comment over 1000 chars rejected', () =>
    assertFails(addDoc(col(borrower()), review({ comment: 'x'.repeat(1001) }))));
  test('cannot review as someone else', () => assertFails(addDoc(col(borrower()), review({ borrowerId: 'sean' }))));
  test('broker cannot leave a review', () => assertFails(addDoc(col(broker()), review({ borrowerId: 'ciaran' }))));
  test('other borrower cannot read it', () => assertFails(getDoc(doc(otherBorrower(), 'reviews/r1'))));
  test('no edits', () => assertFails(updateDoc(doc(borrower(), 'reviews/r1'), { rating: 1 })));
  test('no deletes', () => assertFails(deleteDoc(doc(borrower(), 'reviews/r1'))));
});
