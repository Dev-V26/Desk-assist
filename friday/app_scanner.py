# friday/app_scanner.py
import os
import win32com.client


def scan_start_menu_for_apps():
    """
    Scans Start Menu shortcuts and extracts real executable paths.
    Returns a dictionary: {app_name: exe_path}
    """
    apps = {}

    # Common Start Menu dirs
    start_menu_paths = [
        r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
    ]

    shell = win32com.client.Dispatch("WScript.Shell")

    for root_dir in start_menu_paths:
        if not os.path.exists(root_dir):
            continue

        for root, dirs, files in os.walk(root_dir):
            for file in files:
                if file.lower().endswith(".lnk"):
                    full_path = os.path.join(root, file)
                    try:
                        shortcut = shell.CreateShortcut(full_path)
                        target = shortcut.TargetPath

                        if target and target.lower().endswith(".exe"):
                            name = os.path.splitext(file)[0].lower()
                            apps[name] = target
                    except Exception as e:
                        print("Error reading shortcut:", full_path, e)

    return apps


def generate_apps_map_json(output_path="apps_map.json"):
    apps = scan_start_menu_for_apps()
    import json
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(apps, f, indent=4)

    print(f"App scan complete. {len(apps)} apps indexed.")
    print(f"Saved to: {output_path}")
    return apps
