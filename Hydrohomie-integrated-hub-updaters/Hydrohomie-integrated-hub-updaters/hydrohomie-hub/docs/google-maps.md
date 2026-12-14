# Google Maps in the resident app

Without a key the app uses the free OpenStreetMap map. With a key it uses Google Maps. If the key is wrong, blocked or the phone is offline, it switches back to the OpenStreetMap map by itself, so the app never ends up with a blank map.

## Get a key
1. Go to console.cloud.google.com and sign in with a Google account.
2. Create a project (name it HydroHomie).
3. **Billing:** Google requires a billing account on the project (this needs a card). Google Maps Platform has a monthly free usage allowance. Check the current limits on Google's pricing page and set a **budget alert** and a **daily quota cap** so a surprise bill is not possible.
4. Open **APIs & Services > Library**, search **Maps JavaScript API**, click **Enable**.
5. Open **APIs & Services > Credentials > Create credentials > API key**.
6. Click the key, then **Application restrictions: Websites**, and add your addresses, for example `https://yourname.duckdns.org/*` and `https://*.trycloudflare.com/*`. Under **API restrictions**, choose **Maps JavaScript API**. This keeps others from using your key.

## Turn it on
Add this line to `.env` and restart the hub:
```
GOOGLE_MAPS_API_KEY=your-key
```
Open the app. The map should show Google's tiles with the same flood zones, evacuation centers and your position.

## Notes
- The key is visible to anyone who opens the app. That is normal for Maps keys, which is why the website restriction in step 6 matters.
- The staff pages already have "Open in Google Maps" links for each SOS location. Those need no key.
