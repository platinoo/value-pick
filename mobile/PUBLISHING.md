# Publishing Platino Picks and Platino Stocks

Everything in the code is ready. These are the steps only you can do, because they need your accounts, your Mac and your signing keys. Do them once per app (`pick` and `stocks`).

Store texts, age-rating and privacy answers: `mobile/STORE_LISTINGS.md`
Privacy policy URL: https://platinoo.github.io/value-pick/privacy.html

---

## 0. One-time setup on your Mac

1. Install **Node.js 24** from https://nodejs.org (the "LTS" button).
2. Open **Terminal** and get the code:

   ```
   git clone https://github.com/platinoo/value-pick.git
   cd value-pick/mobile/pick
   npm install
   ```

   (For the other app, use `mobile/stocks`.)

3. Before every new upload, run `git pull` in the `value-pick` folder to get the latest version.

---

## 1. Google Play (Android)

You already have a Play Console account. Check whether it's personal or organisation under **Play Console → Settings → Developer account**.

**a. Build the signed app bundle**
1. In Terminal, in `value-pick/mobile/pick`: `npm run android`. Android Studio opens.
2. Menu **Build → Generate Signed App Bundle or APK… → Android App Bundle → Next**.
3. Under "Key store path" choose **Create new…**. Save it somewhere safe *outside* the project folder, e.g. `Documents/keys/platino-pick.jks`, and choose a password. Set the alias to `upload`.
   **Back this file and its passwords up** (e.g. a password manager plus a USB stick). Every future update must be signed with the same key. Google can reset a lost upload key, but it takes days.
4. Choose **release → Create**. The file is saved as `android/app/release/app-release.aab`.

**b. Create the app in Play Console**
1. **Create app** → name "Platino Picks – Football Odds", default language English (UK), **App**, **Free**.
2. Fill in **App content**: privacy policy URL, ads (No), data safety (no data collected), content rating questionnaire and target audience. For Platino Picks choose **18 and over only**. Use the answers in `STORE_LISTINGS.md`.
3. **Store listing**: name, short and full description, the 512×512 icon (`mobile/pick/assets/store-icon-512.png`), a 1024×500 feature graphic and at least 2 phone screenshots.

**c. Closed test (personal accounts made after Nov 2023)**
1. **Testing → Closed testing → Create track** → upload `app-release.aab`.
2. Add **at least 12 testers** (their Gmail addresses), share the opt-in link, and make sure each one installs the app from the link and keeps it for **14 days**.
3. After 14 days: **Apply for production access**, answer the questions, then release to production.

For updates: in `android/app/build.gradle`, raise `versionCode` by 1 (and `versionName`, e.g. 1.0.1), then repeat step a.

---

## 2. App Store (iPhone)

**a. Accounts and tools**
1. Join the **Apple Developer Program** ($99/year): https://developer.apple.com/programs/enroll (use your Apple ID with two-factor authentication on, and enrol as an Individual).
2. Install **Xcode** from the Mac App Store, open it once and let it install its extra components.

**b. Create the app in App Store Connect**
1. https://appstoreconnect.apple.com → **Apps → + → New App**: iOS, name "Platino Picks – Football Odds", language English (UK), bundle ID `com.platinoo.pick` (register it under Certificates, Identifiers & Profiles → Identifiers if it isn't listed), SKU `platino-pick`.
2. Fill in **App Information** (category Sports, or Finance for Platino Stocks), **Pricing** (Free), **App Privacy** ("Data Not Collected") and **Age Rating** (Platino Picks: answer Yes to Gambling, giving 18+).

**c. Build and upload**
1. In Terminal, in `value-pick/mobile/pick`: `npm run ios`. Xcode opens.
2. Click **App** in the left list → **Signing & Capabilities** → tick **Automatically manage signing** → choose your **Team**.
3. At the top, choose **Any iOS Device (arm64)**, then menu **Product → Archive**.
4. When the Organizer window opens: **Distribute App → App Store Connect → Upload**.
5. After about 15 minutes the build appears in App Store Connect under **TestFlight**. You can install it on your own iPhone with the TestFlight app before submitting.

**d. Submit**
1. In the app's version page, add screenshots (6.9" iPhone: 1320×2868), the description, keywords, support URL and privacy URL from `STORE_LISTINGS.md`.
2. Paste the **review notes** from `STORE_LISTINGS.md` into "Notes" for App Review.
3. Choose the build → **Add for Review → Submit**. Reviews usually take 1–3 days.

For updates: in Xcode, raise the **Version** (e.g. 1.0.1) or **Build** number under the App target → General, then archive and upload again.

---

## If a store rejects an app

Copy the rejection message into a chat with Claude. Common fixes are small: a missing screenshot, an extra age-rating answer, or a wording change in the description.
