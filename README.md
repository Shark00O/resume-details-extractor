# Resume Details Extractor

Got a pile of resumes? This Windows app reads them all and gives you one tidy Excel file.

Drop in PDFs, Word files, scans, photos or a whole ZIP. The app finds each person's name, email, phone, city, skills, jobs, education and more, and puts everything in neat columns.

**It all happens on your own PC.** Nothing is uploaded. There's no account, no subscription, and the app never goes online.

![The results screen](docs/screens/light/07-results.png)

## How to install

1. Download the **Setup** file from the [Releases](../../releases) page (about 100 MB).
2. Double-click it.

That's all. It works on ordinary laptops: no graphics card and no AI model needed.

Windows may show a warning because the app isn't signed with a paid certificate. Click **More info**, then **Run anyway**.

## How to use it

1. Click **Start a new batch** and drop in your resumes.
2. Let it read them. You can pause, or close the app and carry on later.
3. Check anything with a warning sign. Click a value to see exactly where it was found on the page.
4. Click **Export to Excel**.

There's more in the [user guide](USER_GUIDE.md).

## Two ways to read

| | Quick mode | AI mode (optional) |
|---|---|---|
| Needs | Any 64-bit Windows 10 or 11 PC with 8 GB of memory | The AI model (3 GB) and a graphics card with at least 6 GB |
| Speed | About 1 second per resume on four processor cores. Scans take longer | About 3 to 4 seconds per resume |
| Good at | Normal resumes in all common layouts | Unusual layouts and wording |

The app picks for you. Without the model or a suitable graphics card it uses Quick mode. You can change this in Settings.

**Want the AI too?** Download the [AI model](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf) (3 GB), put it in the same folder as the Setup file, and run Setup again.

## Good to know

- **It doesn't guess.** If something isn't in the resume, the cell stays empty.
- **It can make mistakes.** Quick mode was tested on 150 made-up resumes it had never seen. Every name, phone number and email was right. Real resumes are messier: on unusual layouts expect about 9 in 10 details to be right, so check the important ones. [See all the results](docs/ACCURACY.md).
- **It keeps your PC usable.** It works quietly in the background and reads fewer files at once on small PCs.
- **Your data is locked away.** Everything the app stores is encrypted for your Windows account. You can add a passcode too.

You'll need about 500 MB of free space, or 4 GB with the AI model.

## Licence

Free to use, change and share under the [MIT licence](LICENSE). The parts it's built on have [their own licences](docs/LICENCES.md).

## More

[What it can't do yet](docs/KNOWN_LIMITATIONS.md) · [How your data is protected](THREAT_MODEL.md) · [Security checks](AUDIT.md) · [For developers](docs/DEVELOPING.md)
