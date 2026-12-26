# Putting the dashboard online

These steps use Streamlit Community Cloud, which is free. It copies the project from
GitHub and runs it. You need a GitHub account.

## 1. Put the project on GitHub

Use GitHub Desktop. Do not drag the files onto the GitHub website: that ignores
`.gitignore` and could upload your logins.

1. Install GitHub Desktop and sign in.
2. Choose **File > Add local repository** and pick the project folder. It offers to
   create a repository there. Accept.
3. Look through the list of files. `dashboard/users.csv` must **not** be in it.
   `data/transactions.csv`, `data/accounts.csv` and `data/blacklist.csv` must be.
4. Commit, then choose **Publish repository** and keep it private.

## 2. Start it on Streamlit Community Cloud

1. Open https://share.streamlit.io, sign in with GitHub and choose to create an app.
2. Pick your repository and set the main file to `dashboard/app.py`.
3. Open **Advanced settings**. Choose the newest Python version offered.
4. In **Secrets**, write one line with a long code of your own:

   ```
   setup_code = "write your own long code here"
   ```

5. Deploy, and open the address it gives you.

## 3. Create the admin

The page asks for the setup code once, then for a name and password. Without the code
nobody can become the admin. Your logins from your own computer are not copied.

## Good to know

- **Logins and added payments can disappear.** The host does not promise to keep files.
  After a restart it may begin again from GitHub. You then create the admin again with
  the same code. For a class demo this is fine. Keeping them would need a database, and
  this project may not use one.
- **Sharing.** An app from a private repository is private at first. You choose who can
  open it in the app's **Share** settings.
- **Updating.** Commit and push in GitHub Desktop. The online app then updates.
- **Viva.** Keep a copy on a laptop too, in case the internet fails.
