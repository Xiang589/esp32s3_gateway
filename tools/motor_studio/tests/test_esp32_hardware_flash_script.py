from pathlib import Path


def test_hardware_flash_cmd_invokes_powershell_helper():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Flash-ESP32-MQTT.cmd").read_text(encoding="utf-8")

    assert "tools\\esp32_mqtt_flash.ps1" in script
    assert "-ExecutionPolicy Bypass" in script


def test_hardware_flash_helper_writes_local_defaults_under_ignored_build_dir():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert "build/esp32-mqtt-local.defaults" in script
    assert "CONFIG_GATEWAY_WIFI_STA_SSID" in script
    assert "CONFIG_GATEWAY_WIFI_STA_PASSWORD" in script
    assert "CONFIG_GATEWAY_MQTT_BROKER_HOST" in script
    assert "SDKCONFIG_DEFAULTS=sdkconfig.defaults;build/esp32-mqtt-local.defaults" in script
    assert "idf.py" in script
    assert '"flash"' in script
    assert '"monitor"' in script
    assert "-p" in script


def test_hardware_flash_helper_can_prompt_for_password_when_omitted():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert "[string]$Password = \"\"" in script
    assert "Read-Host -AsSecureString" in script
    assert "SecureStringToBSTR" in script
    assert "ZeroFreeBSTR" in script


def test_hardware_flash_helper_writes_local_defaults_as_utf8_lines_without_bom():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert "[System.IO.File]::WriteAllLines" in script
    assert "[System.Text.UTF8Encoding]::new($false)" in script


def test_hardware_flash_helper_keeps_each_local_default_on_its_own_array_entry():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert "('CONFIG_GATEWAY_WIFI_STA_SSID=\"" in script
    assert "('CONFIG_GATEWAY_WIFI_STA_PASSWORD=\"" in script
    assert "('CONFIG_GATEWAY_MQTT_BROKER_HOST=\"" in script
    assert "('CONFIG_GATEWAY_MQTT_DEVICE_ID=\"" in script


def test_hardware_flash_helper_propagates_idf_exit_code():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert "$idfExitCode = $LASTEXITCODE" in script
    assert "exit $idfExitCode" in script


def test_hardware_flash_helper_uses_dedicated_idf_build_directory():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert '$buildDir = "build/esp32-mqtt-idf"' in script
    assert '"-B", $buildDir' in script


def test_hardware_flash_helper_cleans_only_its_invalid_build_directory():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "tools" / "esp32_mqtt_flash.ps1").read_text(encoding="utf-8")

    assert 'Join-Path $buildDir "CMakeCache.txt"' in script
    assert '$resolvedBuildDir.Path.StartsWith($repoRoot.Path' in script
    assert "Remove-Item -LiteralPath $resolvedBuildDir.Path -Recurse -Force" in script
