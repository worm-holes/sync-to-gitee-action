VERSION=$(cat ./*/version)
git clone https://Genius-Society:$GITEE_TOKEN@gitee.com/Genius-Society/rogsoft_cloudreve.git ../gitee_repo
rm -rf .git
cp -rf ../gitee_repo/.git ./
if [ -n "$(git status --porcelain)" ]; then
	echo "Files are different, committing changes..."
	git add .
	git commit -m "Upd ver to $VERSION at $(date '+%Y-%m-%d %H:%M:%S')"
	git push
fi
