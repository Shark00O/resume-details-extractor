# Clean-PC test

Not done yet. It needs Windows Sandbox or another PC.

**Set up once:** Windows Settings > System > Optional features > More Windows features > tick *Windows Sandbox* > restart. Change the two folders in `clean_pc_test.wsb` to match your PC, then double-click it. It opens an empty Windows with no internet and no Python.

- [ ] Run `C:\release\ResumeDetailsExtractor-1.0.0-Setup.exe`, install for all users
- [ ] The app opens within 3 seconds from the Start Menu
- [ ] Add 5 files from `C:\fake resumes`, read them, see results (runs on the processor, about a minute each)
- [ ] Click a value: the page shows the highlight
- [ ] Export to Excel; export again with the same name: a second file appears
- [ ] Close the app during processing, open it again, continue the batch
- [ ] Run Setup again (update): the batch is still in History
- [ ] Uninstall, choose **No**: reinstall, the batch is still there
- [ ] Uninstall, choose **Yes**: `%LOCALAPPDATA%\ResumeDetailsExtractor` is gone
