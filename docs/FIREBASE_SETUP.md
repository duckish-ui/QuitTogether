# Moving QuitTogether to a new Firebase project

The old Firebase project is no longer reachable, so the app starts fresh on a
new project. The free **Spark** plan covers everything here: Auth, Firestore
and Storage. No credit card is needed. (Cloud Functions need the paid Blaze
plan; the app works without them. The only function, `onUserDeleted`, is a
cleanup step you can deploy later.)

## 1. Create the project (you, in the browser, about 10 minutes)

1. Go to <https://console.firebase.google.com>, then **Add project**. Name it
   `quittogether`. Google Analytics is optional.
2. **Build → Authentication → Get started**. Enable **Email/Password**,
   **Google** and **Anonymous** (the guest mode). Apple sign-in needs an
   Apple developer account, so skip it unless you have one.
3. **Build → Firestore Database → Create database**. Pick a region near your
   users (for example `us-west2`) and start in **production mode**. The rules
   below lock it down.

## 2. Point the app at it

The easiest way is the FlutterFlow-free route with the FlutterFire CLI (needs
the Flutter SDK, which is free):

```powershell
dart pub global activate flutterfire_cli
cd C:\Users\vijay\Documents\QuitTogether
flutterfire configure --project=<your-project-id>
```

That regenerates the three config files that still point at the old project:

* `android/app/google-services.json`
* `ios/Runner/GoogleService-Info.plist`
* the web config in `lib/backend/firebase/firebase_config.dart` (if
  `flutterfire` writes `lib/firebase_options.dart` instead, copy its web
  values into `firebase_config.dart`)

These client config files are safe to commit: they identify the project, they
don't grant access. The security rules do that.

For Google sign-in on Android, add your debug SHA-1 under **Project settings →
Your apps → Android**:

```powershell
cd android; .\gradlew signingReport
```

## 3. Deploy the security rules and indexes

```powershell
npm install -g firebase-tools
firebase login
cd C:\Users\vijay\Documents\QuitTogether\firebase
firebase use --add <your-project-id>
firebase deploy --only firestore:rules,firestore:indexes
```

## 4. A service-account key for the ML export (later, read-only use)

Only needed when there is data to export, in a few weeks:

**Project settings → Service accounts → Generate new private key.** Save it
outside the repo (for example `C:\Users\vijay\keys\quittogether-sa.json`) and
never commit or paste it. Then:

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS="C:\Users\vijay\keys\quittogether-sa.json"
cd C:\Users\vijay\Documents\QuitTogether\ml
.venv\Scripts\python -m qt_ml.export_firestore --count-only
```

## 5. Gemini key

Create a free key at <https://aistudio.google.com/apikey> and pass it at build
time, as the README says (`--dart-define=GEMINI_API_KEY=...`). Use the same key
as the `GEMINI_API_KEY` environment variable for the Python trigger eval.

## How much data before training?

Rough floor for a first honest model: about 50 consenting users who log for 3+
weeks, giving a few hundred slips. `--count-only` prints
`users_with_10plus_check_ins` and `check_ins_by_type` so you can check. Below
that, report the trigger-classifier F1 and the shipped pipeline, and say the
risk model is waiting on data, rather than training on too little.
