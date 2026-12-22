@echo off
rem Runs the whole backend for friends: accounts, Find Match, friends and parties, with two
rem matchmaking servers, open to the internet, and game\Builds\Recoil-for-friends.zip to send them.
rem Just to play together this is not needed: Host Server, beside the game folder, gives you a code.
rem Run Update first. Leave the window open while you play; press Enter in it to stop.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0host-for-friends.ps1"
