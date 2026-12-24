# Resume Details Extractor

Got a pile of resumes? This Windows app reads them all and gives you one tidy Excel file.

Drop in PDFs, Word files, scans, photos or a whole ZIP. The app finds each person's name, email, phone, city, skills, jobs, education and more, and puts everything in neat columns.

**It all happens on your own PC.** Nothing is uploaded. There's no account, no subscription, and the app never goes online.

![The results screen](docs/screens/light/07-results.png)

## How to install

1. Download the **Setup** file from the [Releases](../../releases) page.
2. Download the [AI model](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf) (3 GB). It's too big for GitHub, so it comes from its own page.
3. Put both files in the same folder and double-click the Setup file.

Windows may show a warning because the app isn't signed with a paid certificate. Click **More info**, then **Run anyway**.

## How to use it

1. Click **Start a new batch** and drop in your resumes.
2. Let it read them. You can pause, or close the app and carry on later.
3. Check anything with a warning sign. Click a value to see exactly where it was found on the page.
4. Click **Export to Excel**.

There's more in the [user guide](USER_GUIDE.md).

## Good to know

- **It doesn't guess.** If something isn't in the resume, the cell stays empty.
- **It can make mistakes.** In a test with 272 made-up resumes, every email and phone number was right and 98.9% of names were. Real resumes are messier, so check the important details. [See all the results](docs/ACCURACY.md).
- **It's quicker with a graphics card.** About 3 to 4 seconds per resume on an NVIDIA laptop card, and about 30 seconds without one.
- **Your data is locked away.** Everything the app stores is encrypted for your Windows account. You can add a passcode too.

You'll need Windows 10 or 11 (64-bit), 8 GB of memory (16 GB is better) and about 4 GB of free space.

## Licence

Free to use, change and share under the [MIT licence](LICENSE). The parts it's built on have [their own licences](docs/LICENCES.md).

## More

[What it can't do yet](docs/KNOWN_LIMITATIONS.md) · [How your data is protected](THREAT_MODEL.md) · [Security checks](AUDIT.md) · [For developers](docs/DEVELOPING.md)
