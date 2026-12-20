# QuitTogether 🚭

A mobile app that helps people quit smoking and stay smoke-free, with an AI coach, goal tracking, daily check-ins and local rehab-center lookup in one place.

Built for the **2024 Congressional App Challenge**.

## Features

- **QuitBot, the AI coach**: a chat assistant powered by Google Gemini that answers questions and talks users through cravings
- **Goals**: set short-term and long-term goals such as *Staying Smoke-Free*, *Avoiding a Trigger* and *Practicing Mindfulness*, and track them on a personal dashboard
- **Check-ins**: log cravings, slips, mood and triggers (see the ML layer below)
- **Find support close to home**: enter a zip code to get nearby rehab and treatment centers, with addresses and phone numbers
- **News feed**: recent articles pulled from the Google News API
- **Accounts**: sign up with email, Google or Apple through Firebase Authentication, or continue as a guest; delete your account and its data any time from Profile

## ML layer (in progress)

QuitTogether is adding two measured ML features and a grounded coach. All
three are measured against a simple baseline, and only real, consented data
counts as a result.

- **Check-ins:** users log cravings, slips, mood and triggers. Opt-in consent
  covers de-identified use for training.
- **Craving-risk nudges:** a small model scores each check-in on the phone
  (TensorFlow Lite) and, when risk is high, offers to open QuitBot. It is
  trained in Python (`ml/`) on a time split against a "nudge every evening"
  baseline.
- **Trigger detection:** Gemini maps free-text notes to one of six triggers,
  scored against hand labels with per-trigger F1.
- **Grounded QuitBot:** answers health questions from CDC, NIH and
  smokefree.gov pages with citations, and routes crisis messages to 988.

Details: [`ml/README.md`](ml/README.md) ·
[data contract](docs/ml/DATA_CONTRACT.md) ·
[design decisions](DECISIONS.md) ·
[Firebase setup](docs/FIREBASE_SETUP.md)

## Tech stack

| Layer | Tools |
|---|---|
| App | Flutter (Dart), built with FlutterFlow; runs on iOS, Android and web |
| Backend | Firebase Authentication, Cloud Firestore, Firebase Storage |
| AI | Google Gemini (`google_generative_ai`), TensorFlow Lite (`tflite_flutter`) |
| ML pipeline | Python, pandas, scikit-learn, TensorFlow (export only) |
| CI | GitHub Actions: Flutter analyze/test, Python tests, QuitBot evals |
| APIs | Google News via RapidAPI |

## Project structure

| Path | What it is |
|---|---|
| `lib/ai_chatbot/` | QuitBot chat screen |
| `lib/dashboard/` | Home dashboard |
| `lib/rehab/`, `lib/zipcodefinder/` | Rehab-center lookup by zip code |
| `lib/check_in/` | Check-in screen |
| `lib/pages/` | Login, onboarding, profile and goals (stored in the `budgets` collection, a name kept from the original template) |
| `lib/account/` | In-app account deletion |
| `lib/components/book_appointment/` | Appointment booking (built but not yet on a screen) |
| `lib/backend/` | Firestore schema, API calls and the Gemini client |
| `lib/auth/` | Firebase sign-in providers |

## Run it

Requires the [Flutter SDK](https://docs.flutter.dev/get-started/install) (stable channel).

```bash
cp secrets.example.json secrets.json   # then put your keys in secrets.json
flutter pub get
flutter run --dart-define-from-file=secrets.json
```

`secrets.json` is git-ignored, so keys never land in the repo. They are passed in at build time; without them the app still runs, but QuitBot and the news feed won't load. Before a public release, move the app's Gemini calls behind Firebase AI Logic with App Check, because any key compiled into an app can be extracted from it.

To use your own backend, create a Firebase project and replace the config in `lib/backend/firebase/firebase_config.dart`, `android/app/google-services.json` and `ios/Runner/GoogleService-Info.plist`.
