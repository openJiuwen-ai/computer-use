# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Build the disposable test app without adding signing keys or IDE state to the checkout."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BUNDLE = "org.openjiuwen.harmonyfixture"


def write(root, name, content):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


def scaffold(root, studio):
    app = {
        "bundleName": BUNDLE,
        "vendor": "openjiuwen",
        "versionCode": 1,
        "versionName": "1.0.0",
        "icon": "$media:icon",
        "label": "$string:title",
    }
    write(root, "AppScope/app.json5", {"app": app})
    write(
        root, "AppScope/resources/base/element/string.json", {"string": [{"name": "title", "value": "Agent test form"}]}
    )
    write(
        root,
        "AppScope/resources/base/media/icon.svg",
        '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
        '<circle cx="25" cy="25" r="20" fill="#0d636f"/></svg>',
    )
    write(root, "oh-package.json5", {"modelVersion": "5.0.0", "name": "fixture", "version": "1.0.0"})
    write(root, "hvigor/hvigor-config.json5", {"modelVersion": "5.0.0", "dependencies": {}})
    sdk = json.loads((studio / "sdk/default/sdk-pkg.json").read_text(encoding="utf-8"))["data"]
    target = sdk["platformVersion"]
    product = {
        "name": "default",
        "compatibleSdkVersion": "5.0.0(12)",
        "targetSdkVersion": target,
        "runtimeOS": "HarmonyOS",
    }
    module = {"name": "entry", "srcPath": "./entry", "targets": [{"name": "default", "applyToProducts": ["default"]}]}
    write(
        root,
        "build-profile.json5",
        {"app": {"products": [product], "buildModeSet": [{"name": "debug"}]}, "modules": [module]},
    )
    for prefix, task in [("", "appTasks"), ("entry/", "hapTasks")]:
        write(
            root,
            prefix + "hvigorfile.ts",
            f"import {{ {task} }} from '@ohos/hvigor-ohos-plugin';\nexport default {{system: {task}, plugins: []}};\n",
        )
    write(root, "entry/oh-package.json5", {"name": "entry", "version": "1.0.0"})
    write(root, "entry/build-profile.json5", {"apiType": "stageMode", "targets": [{"name": "default"}]})
    ability = {
        "name": "FormAbility",
        "srcEntry": "./ets/FormAbility.ets",
        "exported": True,
        "startWindowIcon": "$media:icon",
        "startWindowBackground": "$color:background",
        "skills": [{"entities": ["entity.system.home"], "actions": ["action.system.home"]}],
    }
    entry = {
        "name": "entry",
        "type": "entry",
        "deviceTypes": ["phone"],
        "deliveryWithInstall": True,
        "installationFree": False,
        "mainElement": "FormAbility",
        "pages": "$profile:main_pages",
        "abilities": [ability],
    }
    main = root / "entry/src/main"
    write(main, "module.json5", {"module": entry})
    write(main, "resources/base/element/color.json", {"color": [{"name": "background", "value": "#FFFFFF"}]})
    write(main, "resources/base/profile/main_pages.json", {"src": ["pages/Index"]})
    write(main, "ets/FormAbility.ets", Path(__file__).with_name("FormAbility.ets").read_text(encoding="utf-8"))
    write(main, "ets/pages/Index.ets", Path(__file__).with_name("Index.ets").read_text(encoding="utf-8"))


def build(output):
    studio = Path(os.environ["DEVECO_HOME"])
    tool = studio / "tools/hvigor/bin/hvigorw"
    env = dict(os.environ, DEVECO_SDK_HOME=str(studio / "sdk"), JAVA_HOME=str(studio / "jbr/Contents/Home"))
    env["PATH"] = os.pathsep.join([str(studio / "tools/node/bin"), str(studio / "tools/ohpm/bin"), env["PATH"]])
    with TemporaryDirectory() as folder:
        root = Path(folder)
        scaffold(root, studio)
        subprocess.run(
            [str(tool), "assembleHap", "--mode", "module", "-p", "module=entry@default", "--no-daemon"],
            cwd=root,
            env=env,
            check=True,
            timeout=300,
        )
        (hap,) = (root / "entry/build").glob("**/entry-default-unsigned.hap")
        shutil.copyfile(hap, output)


if __name__ == "__main__":
    build(sys.argv[1])
