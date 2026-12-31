[Setup]
AppName=Archive++
AppVersion=3.1
DefaultDirName={autopf}\Archive++
OutputBaseFilename=Archive++-Setup
LicenseFile=EULA.txt
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Archive++.exe

[Files]
Source: "dist\Archive++.exe"; DestDir: "{app}"
Source: "EULA.txt"; DestDir: "{app}"

[Icons]
Name: "{group}\Archive++"; Filename: "{app}\Archive++.exe"
Name: "{autodesktop}\Archive++"; Filename: "{app}\Archive++.exe"
