"""State machines for safe RS485 panel navigation and LCD-verified parameter writes."""

from datetime import timedelta

from alarms import (
    STATUS_BIT_CH_PUMP,
    STATUS_BIT_FAN,
    STATUS_BIT_FEEDER,
    normalize_lcd_text,
)


class PresetModeController:
    """Bezpečný stavový automat pro cyklické doklikání požadovaného pracovního režimu."""

    MAX_STEPS = 10
    MAX_UNIQUE_MODES = 6
    MAX_HOME_RETRIES = 3
    MAX_STALL_RETRIES = 2
    PRESS_COUNT = 1
    RELEASE_COUNT = 2
    RELEASE_COOLDOWN_S = 0.4
    HOME_WAIT_S = 0.6
    MODE_WAIT_S = 2.0

    def __init__(self) -> None:
        self.state = "IDLE"
        self.target_code: str | None = None
        self.press_count = 0
        self.release_count = 0
        self.steps = 0
        self.home_retries = 0
        self.stall_retries = 0
        self.prev_code: str | None = None
        self.seen_codes: set[str] = set()
        self.release_until = 0.0
        self.wait_until = 0.0
        self.last_message = ""

    @property
    def active(self) -> bool:
        return self.state != "IDLE"

    def reset(self) -> None:
        self.state = "IDLE"
        self.target_code = None
        self.press_count = 0
        self.release_count = 0
        self.steps = 0
        self.home_retries = 0
        self.stall_retries = 0
        self.prev_code = None
        self.seen_codes = set()
        self.release_until = 0.0
        self.wait_until = 0.0

    def start(self, target_code: str, is_main_screen: bool, current_code: str | None) -> bool:
        cur = (current_code or "").strip().upper() or None
        target = target_code.strip().upper()
        if is_main_screen and cur == target:
            self.last_message = f"režim už je {target}, přeskakuji."
            self.reset()
            return False

        self.target_code = target
        self.steps = 0
        self.home_retries = 0
        self.stall_retries = 0
        self.press_count = 0
        self.release_until = 0.0

        if is_main_screen:
            self.prev_code = cur
            self.seen_codes = {cur} if cur else set()
            self.state = "SEND_MODE"
            self.last_message = f"přepínám pracovní režim {cur or '?'} -> {target}..."
        else:
            self.prev_code = None
            self.seen_codes = set()
            self.state = "SEND_HOME"
            self.last_message = f"vracím DOMŮ před přepnutím režimu na {target}..."
        return True

    def tick(self, now: float, is_main_screen: bool, current_code: str | None) -> str | None:
        cur = (current_code or "").strip().upper() or None
        if self.state == "WAIT_HOME":
            if is_main_screen and cur:
                if cur == self.target_code:
                    self.last_message = f"režim už je {cur}, přeskakuji."
                    self.reset()
                    return "done"
                if now < self.release_until:
                    return None
                self.prev_code = cur
                self.seen_codes = {cur}
                self.press_count = 0
                self.state = "SEND_MODE"
                return None
            if now >= self.wait_until:
                if self.home_retries < self.MAX_HOME_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "SEND_HOME"
                    return None
                self.last_message = (
                    f"nepodařilo se vrátit na hlavní obrazovku před přepnutím na {self.target_code}."
                )
                self.reset()
                return "aborted"
        elif self.state == "WAIT_CHANGE":
            if is_main_screen and cur == self.target_code:
                self.last_message = f"režim úspěšně přepnut na {cur} ({self.steps} kroků)."
                self.reset()
                return "done"
            if now < self.release_until:
                return None
            if is_main_screen and cur and cur != self.prev_code:
                self.stall_retries = 0
                if cur in self.seen_codes or len(
                        self.seen_codes) >= self.MAX_UNIQUE_MODES or self.steps >= self.MAX_STEPS:
                    seen_list = ", ".join(sorted(self.seen_codes))
                    self.last_message = (
                        f"režim {self.target_code} není v cyklu kotle dostupný "
                        f"(viděno: {seen_list}), ponechávám {cur}."
                    )
                    self.reset()
                    return "aborted"
                self.seen_codes.add(cur)
                self.prev_code = cur
                self.press_count = 0
                self.state = "SEND_MODE"
                return None
            if now >= self.wait_until:
                if is_main_screen and self.stall_retries < self.MAX_STALL_RETRIES and self.steps < self.MAX_STEPS:
                    self.stall_retries += 1
                    self.press_count = 0
                    self.state = "SEND_MODE"
                    return None
                self.last_message = f"přepínání režimu na {self.target_code} vypršelo bez odezvy kotle."
                self.reset()
                return "aborted"
        return None

    def next_tx_action(self, now: float) -> tuple[str, bool] | None:
        if self.state == "SEND_HOME":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RELEASE_HOME"
            return ("zpet", True)
        if self.state == "RELEASE_HOME":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.release_until = now + self.RELEASE_COOLDOWN_S
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "WAIT_HOME"
            return ("idle", False)
        if self.state == "SEND_MODE":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RELEASE_MODE"
            return ("zmena_rezimu", True)
        if self.state == "RELEASE_MODE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.steps += 1
                self.release_until = now + self.RELEASE_COOLDOWN_S
                self.wait_until = now + self.MODE_WAIT_S
                self.state = "WAIT_CHANGE"
            return ("idle", False)
        return None


class ParameterWriteController:
    """Bezpečný stavový automat pro LCD-ověřený zápis parametru hlavního menu."""

    MAX_HOME_RETRIES = 3
    MAX_RETURN_RETRIES = 5
    MAX_FIND_STEPS = 30
    MAX_FIND_PASSES = 2
    MAX_EDIT_STEPS = 220
    MAX_UNCHANGED_STEPS = 2
    MAX_REVERSALS = 1
    PRESS_COUNT = 1
    RELEASE_COUNT = 2

    HOME_WAIT_S = 0.6
    FIND_WAIT_S = 1.1
    FIND_MIN_WAIT_S = 0.4
    EDIT_ENTER_WAIT_S = 0.5
    EDIT_STEP_WAIT_S = 1.2
    EDIT_STEP_MIN_WAIT_S = 0.2
    EDIT_SAVE_WAIT_S = 0.5

    def __init__(self) -> None:
        self.state = "IDLE"
        self.param_key: str | None = None
        self.last_param_key: str | None = None
        self.target_val: int | None = None
        self.initial_val: int | None = None
        self.current_val: int | None = None
        self.final_value: int | None = None
        self.final_is_off: bool = False
        self._target_is_off: bool = False
        self.page_title_norm = ""
        self._find_btn = "sipka_dolu"
        self._is_service_menu = False
        self._service_entry_snap: tuple[str, str, str, str] | None = None
        self._service_sub_first_title = ""
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self._last_find_snap: tuple[str, str, str, str] | None = None
        self._step_sent_at = 0.0
        self._edit_step_sent_at = 0.0
        self.edit_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._step_dir: str | None = None
        self._prev_step_val: int | None = None
        self._title_mismatch_count = 0
        self._live_candidate_val: int | None = None
        self._live_candidate_count = 0
        self._confirmed_live_val: int | None = None
        self._outcome = "aborted"
        self.wait_until = 0.0
        self.last_message = ""

    @property
    def active(self) -> bool:
        return self.state != "IDLE"

    def reset(self) -> None:
        self.state = "IDLE"
        self.param_key = None
        self.target_val = None
        self.initial_val = None
        self.current_val = None
        self._target_is_off = False
        self.page_title_norm = ""
        self._find_btn = "sipka_dolu"
        self._is_service_menu = False
        self._service_entry_snap = None
        self._service_sub_first_title = ""
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self._last_find_snap = None
        self._step_sent_at = 0.0
        self._edit_step_sent_at = 0.0
        self.edit_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._step_dir = None
        self._prev_step_val = None
        self._title_mismatch_count = 0
        self._live_candidate_val = None
        self._live_candidate_count = 0
        self._confirmed_live_val = None
        self._outcome = "aborted"
        self.wait_until = 0.0

    def _set_final(self, val: int) -> None:
        key = self.param_key or self.last_param_key
        spec = get_writable_param_spec(key) if key else None
        if spec is not None and spec.is_bool:
            self.final_is_off = False
            self.final_value = 1 if val else 0
        elif spec is not None and spec.allow_off and val == spec.min_val - 1:
            self.final_is_off = True
            self.final_value = 0
        else:
            self.final_is_off = False
            self.final_value = val

    def _format_value_label(self, val: int) -> str:
        key = self.param_key or self.last_param_key
        spec = get_writable_param_spec(key) if key else None
        if spec is not None and spec.is_bool:
            return "ANO" if val else "NE"
        if spec is not None and spec.allow_off and val == spec.min_val - 1:
            return "VYP"
        return str(val)

    def start(self, param_key: str, target_val: int | bool | None, is_main_screen: bool) -> bool:
        spec = get_writable_param_spec(param_key)
        if spec is None:
            self.last_message = f"parametr '{param_key}' není zapisovatelný."
            self.last_param_key = None
            self.final_value = None
            self.final_is_off = False
            return False

        if spec.is_bool:
            if isinstance(target_val, bool):
                internal_target = 1 if target_val else 0
            elif isinstance(target_val, int) and target_val in (0, 1):
                internal_target = target_val
            else:
                self.last_message = f"neplatná boolean hodnota {target_val!r} pro parametr '{param_key}'."
                self.last_param_key = param_key
                self.final_value = None
                self.final_is_off = False
                return False
            target_is_off = False
        elif spec.allow_off and (target_val is None or target_val == 0):
            internal_target = spec.min_val - 1
            target_is_off = True
        elif target_val is None or isinstance(target_val, bool):
            self.last_message = f"parametr '{param_key}' nepodporuje hodnotu {target_val!r}."
            self.last_param_key = param_key
            self.final_value = None
            self.final_is_off = False
            return False
        elif not (spec.min_val <= target_val <= spec.max_val):
            self.last_message = (
                f"hodnota {target_val} pro parametr '{param_key}' je mimo rozsah "
                f"{spec.min_val}..{spec.max_val}."
            )
            self.last_param_key = param_key
            self.final_value = None
            self.final_is_off = False
            return False
        else:
            internal_target = target_val
            target_is_off = False

        self.reset()
        self.param_key = param_key
        self.last_param_key = param_key
        self._is_service_menu = (spec.menu == "service")
        if self._is_service_menu:
            self._find_btn = "sipka_nahoru" if param_key in SERVICE_MENU_SEARCH_UP_PARAMS else "sipka_dolu"
        else:
            self._find_btn = "sipka_nahoru" if param_key in MENU_SEARCH_UP_PARAMS else "sipka_dolu"
        self.target_val = internal_target
        self._target_is_off = target_is_off
        self.final_value = None
        self.final_is_off = False
        target_label = self._format_value_label(internal_target)

        if is_main_screen:
            self.state = "SERVICE_FIND_SEND" if self._is_service_menu else "FIND_SEND_DOWN"
            self.last_message = f"hledám parametr {param_key} pro zápis hodnoty {target_label}..."
        else:
            self.state = "HOME_START_SEND"
            self.last_message = f"vracím DOMŮ před zápisem parametru {param_key} = {target_label}..."
        return True

    def on_live_snapshot(self, snapshot: tuple[str, str, str, str], tr: dict) -> None:
        if self.state != "EDIT_WAIT_VALUE" or self.param_key is None:
            return
        title_norm = normalize_lcd_text(" ".join(snapshot[:3]))
        if title_norm != self.page_title_norm:
            self._title_mismatch_count += 1
            self._live_candidate_val = None
            self._live_candidate_count = 0
            return

        self._title_mismatch_count = 0
        if not snapshot[3].strip():
            # Blinking edit value in blank phase – ignore without resetting progress
            return

        parsed = parse_menu_values(snapshot, tr)
        if self.param_key not in parsed:
            return
        val = extract_editable_param_value(self.param_key, parsed[self.param_key])
        if val is None:
            return

        if self._live_candidate_val == val:
            self._live_candidate_count += 1
        else:
            self._live_candidate_val = val
            self._live_candidate_count = 1
        if self._live_candidate_count >= 2:
            self._confirmed_live_val = val

    def _prepare_next_step(self) -> None:
        self._prev_step_val = self.current_val
        self._step_dir = "sipka_nahoru" if self.target_val > self.current_val else "sipka_dolu"
        self._live_candidate_val = None
        self._live_candidate_count = 0
        self._confirmed_live_val = None
        self._title_mismatch_count = 0
        self.press_count = 0
        self.state = "EDIT_SEND_STEP"

    def _enter_return_home(self, outcome: str) -> None:
        self._outcome = outcome
        self.press_count = 0
        self.home_retries = 0
        self.state = "RETURN_SEND_HOME"

    def tick(
            self,
            now: float,
            is_main_screen: bool,
            stable_snapshot: tuple[str, str, str, str] | None,
            tr: dict,
            edit_mode: bool = False,
    ) -> str | None:
        if self.state == "HOME_START_WAIT":
            if is_main_screen:
                self.press_count = 0
                self.state = "SERVICE_FIND_SEND" if self._is_service_menu else "FIND_SEND_DOWN"
                return None
            if now >= self.wait_until:
                if self.home_retries < self.MAX_HOME_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "HOME_START_SEND"
                    return None
                self.last_message = (
                    f"nepodařilo se vrátit na hlavní obrazovku před zápisem {self.param_key}."
                )
                self.reset()
                return "aborted"

        elif self.state == "SERVICE_FIND_WAIT":
            if edit_mode:
                self.last_message = (
                    f"neočekávaný editační režim při hledání {self.param_key}, bezpečně ruším."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_find_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if stable_snapshot is not None and is_service_menu_page(stable_snapshot):
                self._service_entry_snap = stable_snapshot
                self.press_count = 0
                self.state = "SERVICE_ENTER_SEND"
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_find_snap:
                self.find_same_count += 1
            elif stable_snapshot is not None:
                self.find_same_count = 0
                self._last_find_snap = stable_snapshot
                self.find_steps += 1
            else:
                self.find_same_count += 1

            if self.find_steps > 1 and is_main_screen:
                if self.find_passes + 1 < self.MAX_FIND_PASSES:
                    self.find_passes += 1
                    self.find_steps = 0
                    self.find_same_count = 0
                    self._last_find_snap = stable_snapshot
                    self.press_count = 0
                    self.state = "SERVICE_FIND_SEND"
                    return None
                self.last_message = (
                    f"stránka servisního menu nebyla nalezena před zápisem {self.param_key}."
                )
                self.reset()
                return "aborted"

            if self.find_same_count >= 3 or self.find_steps >= self.MAX_FIND_STEPS:
                self.last_message = (
                    f"stránka servisního menu nebyla nalezena ({self.find_steps} stránek)."
                )
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self.press_count = 0
            self.state = "SERVICE_FIND_SEND"
            return None

        elif self.state == "SERVICE_ENTER_WAIT":
            if edit_mode:
                self.last_message = (
                    f"neočekávaný editační režim při vstupu do servisního menu pro zápis {self.param_key}, bezpečně ruším."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._service_entry_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if (
                    stable_snapshot is None
                    or stable_snapshot == self._service_entry_snap
                    or is_main_screen
                    or is_pin_prompt_page(stable_snapshot)
            ):
                self.last_message = (
                    f"servisní menu vyžaduje PIN nebo se nepodařilo otevřít pro zápis {self.param_key}."
                )
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            parsed = parse_menu_values(stable_snapshot, tr)
            if self.param_key in parsed:
                spec = get_writable_param_spec(self.param_key)
                cur_val = extract_editable_param_value(self.param_key, parsed[self.param_key])
                if cur_val is None and spec is not None:
                    cur_val = 0 if spec.is_bool else (spec.min_val - 1)
                self.initial_val = cur_val
                self.current_val = cur_val
                self._set_final(cur_val)
                if cur_val == self.target_val:
                    label = self._format_value_label(cur_val)
                    self.last_message = f"parametr {self.param_key} už má hodnotu {label}."
                    self._enter_return_home("done")
                    return None
                self.page_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
                self.press_count = 0
                self.state = "EDIT_SEND_ENTER"
                return None

            self._service_sub_first_title = normalize_lcd_text(" ".join(stable_snapshot[:3]))
            self._last_find_snap = stable_snapshot
            self.find_steps = 1
            self.find_passes = 0
            self.find_same_count = 0
            self.press_count = 0
            self.state = "FIND_SEND_DOWN"
            return None

        elif self.state == "FIND_WAIT_PAGE":
            if edit_mode:
                self.last_message = (
                    f"neočekávaný editační režim při hledání {self.param_key}, bezpečně ruším."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_find_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if self._is_service_menu and (
                    is_main_screen or (stable_snapshot is not None and is_service_menu_page(stable_snapshot))
            ):
                self.last_message = (
                    f"servisní menu bylo neočekávaně opuštěno při hledání {self.param_key}."
                )
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            parsed = parse_menu_values(stable_snapshot, tr) if stable_snapshot is not None else {}
            if self.param_key in parsed:
                spec = get_writable_param_spec(self.param_key)
                cur_val = extract_editable_param_value(self.param_key, parsed[self.param_key])
                if cur_val is None and spec is not None:
                    cur_val = 0 if spec.is_bool else (spec.min_val - 1)
                self.initial_val = cur_val
                self.current_val = cur_val
                self._set_final(cur_val)
                if cur_val == self.target_val:
                    label = self._format_value_label(cur_val)
                    self.last_message = f"parametr {self.param_key} už má hodnotu {label}."
                    self._enter_return_home("done")
                    return None
                self.page_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
                self.press_count = 0
                self.state = "EDIT_SEND_ENTER"
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_find_snap:
                self.find_same_count += 1
            elif stable_snapshot is not None:
                self.find_same_count = 0
                self._last_find_snap = stable_snapshot
                self.find_steps += 1
            else:
                self.find_same_count += 1

            if self._is_service_menu:
                wrapped = (
                        self.find_steps > 2
                        and stable_snapshot is not None
                        and self._service_sub_first_title
                        and normalize_lcd_text(" ".join(stable_snapshot[:3])) == self._service_sub_first_title
                )
                if wrapped:
                    if self.find_passes + 1 < self.MAX_FIND_PASSES:
                        self.find_passes += 1
                        self.find_steps = 1
                        self.find_same_count = 0
                        self._last_find_snap = stable_snapshot
                        self.press_count = 0
                        self.state = "FIND_SEND_DOWN"
                        return None
                    self.last_message = (
                        f"parametr {self.param_key} nebyl v servisním menu nalezen ({self.find_passes + 1} průchody)."
                    )
                    self._enter_return_home("aborted")
                    return None
            elif self.find_steps > 1 and is_main_screen:
                if self.find_passes + 1 < self.MAX_FIND_PASSES:
                    self.find_passes += 1
                    self.find_steps = 0
                    self.find_same_count = 0
                    self._last_find_snap = stable_snapshot
                    self.press_count = 0
                    self.state = "FIND_SEND_DOWN"
                    return None
                self.last_message = (
                    f"parametr {self.param_key} nebyl v menu nalezen ({self.find_passes + 1} průchody)."
                )
                self.reset()
                return "aborted"

            if self.find_same_count >= 3 or self.find_steps >= self.MAX_FIND_STEPS:
                self.last_message = (
                    f"parametr {self.param_key} nebyl v menu nalezen ({self.find_steps} stránek)."
                )
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self.press_count = 0
            self.state = "FIND_SEND_DOWN"
            return None

        elif self.state == "EDIT_WAIT_ENTER":
            if now >= self.wait_until:
                self._prepare_next_step()
            return None

        elif self.state == "EDIT_WAIT_VALUE":
            # Safety lock: if ENTER did not enter edit mode, arrow leaves parameter page -> abort without ENTER
            if self._title_mismatch_count >= 2:
                self.last_message = (
                    "opustila se stránka parametru (ENTER neaktivoval editaci), bezpečně ruším zápis."
                )
                self._enter_return_home("aborted")
                return None

            if (
                    self._confirmed_live_val is not None
                    and self._confirmed_live_val != self._prev_step_val
                    and now >= self._edit_step_sent_at + self.EDIT_STEP_MIN_WAIT_S
            ):
                new_val = self._confirmed_live_val
                self.current_val = new_val
                self._set_final(new_val)
                self.unchanged_steps = 0
                new_label = self._format_value_label(new_val)

                if new_val == self.target_val:
                    self.last_message = (
                        f"parametr {self.param_key} nastaven na {new_label} ({self.edit_steps} kroků)."
                    )
                    self._outcome = "done"
                    self.press_count = 0
                    self.state = "EDIT_SEND_SAVE"
                    return None

                crossed = (
                        (self._step_dir == "sipka_nahoru" and new_val > self.target_val)
                        or (self._step_dir == "sipka_dolu" and new_val < self.target_val)
                )
                if crossed:
                    self.reversals += 1
                    if self.reversals > self.MAX_REVERSALS:
                        target_label = self._format_value_label(self.target_val)
                        self.last_message = (
                            f"parametr {self.param_key}: cílová hodnota {target_label} přeskočena, "
                            f"ukládám nejbližší hodnotu {new_label}."
                        )
                        self._outcome = "done"
                        self.press_count = 0
                        self.state = "EDIT_SEND_SAVE"
                        return None

                if self.edit_steps >= self.MAX_EDIT_STEPS:
                    self.last_message = (
                        f"parametr {self.param_key}: dosažen limit kroků, ukládám {new_label}."
                    )
                    self._outcome = "done"
                    self.press_count = 0
                    self.state = "EDIT_SEND_SAVE"
                    return None

                self._prepare_next_step()
                return None

            if now >= self.wait_until:
                spec = get_writable_param_spec(self.param_key) if self.param_key else None
                if spec is not None and spec.is_bool and self.unchanged_steps == 0:
                    self.unchanged_steps = 1
                    self._step_dir = "sipka_dolu" if self._step_dir == "sipka_nahoru" else "sipka_nahoru"
                    self._live_candidate_val = None
                    self._live_candidate_count = 0
                    self._confirmed_live_val = None
                    self._title_mismatch_count = 0
                    self.press_count = 0
                    self.state = "EDIT_SEND_STEP"
                    return None
                self.unchanged_steps += 1
                if self.unchanged_steps >= self.MAX_UNCHANGED_STEPS:
                    if self.current_val != self.initial_val:
                        self._set_final(self.current_val)
                        cur_label = self._format_value_label(self.current_val)
                        self.last_message = (
                            f"parametr {self.param_key}: dosažen limit kotle, ukládám {cur_label}."
                        )
                        self._outcome = "done"
                        self.press_count = 0
                        self.state = "EDIT_SEND_SAVE"
                    else:
                        self.last_message = (
                            f"parametr {self.param_key} nereagoval na šipky při editaci, ruším zápis bez uložení."
                        )
                        self._enter_return_home("aborted")
                else:
                    self._prepare_next_step()
            return None

        elif self.state == "EDIT_WAIT_SAVE":
            if now >= self.wait_until:
                self._enter_return_home(self._outcome)
            return None

        elif self.state == "RETURN_WAIT_HOME":
            if is_main_screen:
                outcome = self._outcome
                self.reset()
                return outcome
            if now >= self.wait_until:
                if self.home_retries < self.MAX_RETURN_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "RETURN_SEND_HOME"
                    return None
                outcome = self._outcome
                self.reset()
                return outcome

        return None

    def next_tx_action(self, now: float) -> tuple[str, bool] | None:
        if self.state == "HOME_START_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "HOME_START_RELEASE"
            return ("zpet", True)
        if self.state == "HOME_START_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "HOME_START_WAIT"
            return ("idle", False)

        if self.state == "SERVICE_FIND_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "SERVICE_FIND_RELEASE"
            return ("sipka_dolu", True)
        if self.state == "SERVICE_FIND_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "SERVICE_FIND_WAIT"
            return ("idle", False)

        if self.state == "SERVICE_ENTER_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "SERVICE_ENTER_RELEASE"
            return ("enter", True)
        if self.state == "SERVICE_ENTER_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + 1.2
                self.state = "SERVICE_ENTER_WAIT"
            return ("idle", False)

        if self.state == "FIND_SEND_DOWN":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIND_RELEASE_DOWN"
            return (self._find_btn, True)
        if self.state == "FIND_RELEASE_DOWN":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "FIND_WAIT_PAGE"
            return ("idle", False)

        if self.state == "EDIT_SEND_ENTER":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "EDIT_RELEASE_ENTER"
            return ("enter", True)
        if self.state == "EDIT_RELEASE_ENTER":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.EDIT_ENTER_WAIT_S
                self.state = "EDIT_WAIT_ENTER"
            return ("idle", False)

        if self.state == "EDIT_SEND_STEP":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "EDIT_RELEASE_STEP"
            return (self._step_dir, True)
        if self.state == "EDIT_RELEASE_STEP":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.edit_steps += 1
                self._edit_step_sent_at = now
                self.wait_until = now + self.EDIT_STEP_WAIT_S
                self.state = "EDIT_WAIT_VALUE"
            return ("idle", False)

        if self.state == "EDIT_SEND_SAVE":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "EDIT_RELEASE_SAVE"
            return ("enter", True)
        if self.state == "EDIT_RELEASE_SAVE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.EDIT_SAVE_WAIT_S
                self.state = "EDIT_WAIT_SAVE"
            return ("idle", False)

        if self.state == "RETURN_SEND_HOME":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RETURN_RELEASE_HOME"
            return ("zpet", True)
        if self.state == "RETURN_RELEASE_HOME":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "RETURN_WAIT_HOME"
            return ("idle", False)

        return None


class TimeSyncController:
    """Bezpečný stavový automat pro synchronizaci času kotle (ENTER -> ENTER edit -> šipka nahoru další pole)."""

    FIELDS: tuple[tuple[str, int], ...] = (("hour", 24), ("minute", 60), ("day", 7))
    MAX_HOME_RETRIES = 3
    MAX_RETURN_RETRIES = 5
    MAX_FIND_STEPS = 30
    MAX_FIELD_STEPS = 35
    MAX_UNCHANGED_STEPS = 2
    MAX_REVERSALS = 1
    PRESS_COUNT = 1
    RELEASE_COUNT = 2

    HOME_WAIT_S = 0.6
    FIND_WAIT_S = 1.1
    SUBMENU_WAIT_S = 0.7
    EDIT_ENTER_WAIT_S = 0.5
    EDIT_STEP_WAIT_S = 1.2
    EDIT_SAVE_WAIT_S = 0.5
    COMMIT_WAIT_TIMEOUT_S = 20.0

    def __init__(self) -> None:
        self.state = "IDLE"
        self.field_index = 0
        self.field_title_norm = ""
        self.initial_val: int | None = None
        self.current_val: int | None = None
        self.edited_any = False
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_same_count = 0
        self._last_find_snap: tuple[str, str, str, str] | None = None
        self._submenu_enter_prev_snap: tuple[str, str, str, str] | None = None
        self._prev_field_snap: tuple[str, str, str, str] | None = None
        self._prev_field_title_norm = ""
        self._step_sent_at = 0.0
        self.field_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._step_dir: str | None = None
        self._prev_step_val: int | None = None
        self._title_mismatch_count = 0
        self._live_candidate_val: int | None = None
        self._live_candidate_count = 0
        self._confirmed_live_val: int | None = None
        self._abort_after_save = False
        self._outcome = "aborted"
        self.wait_for_minute_boundary = False
        self.commit_dt = None
        self.lead_s = 10.0
        self._initial_drift_minutes: int | None = None
        self._commit_wait_started_at = 0.0
        self._commit_slipped = False
        self.wait_until = 0.0
        self.last_message = ""

    @property
    def active(self) -> bool:
        return self.state != "IDLE"

    def reset(self) -> None:
        self.state = "IDLE"
        self.field_index = 0
        self.field_title_norm = ""
        self.initial_val = None
        self.current_val = None
        self.edited_any = False
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_same_count = 0
        self._last_find_snap = None
        self._submenu_enter_prev_snap = None
        self._prev_field_snap = None
        self._prev_field_title_norm = ""
        self._step_sent_at = 0.0
        self.field_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._step_dir = None
        self._prev_step_val = None
        self._title_mismatch_count = 0
        self._live_candidate_val = None
        self._live_candidate_count = 0
        self._confirmed_live_val = None
        self._abort_after_save = False
        self._outcome = "aborted"
        self.wait_for_minute_boundary = False
        self.commit_dt = None
        self.lead_s = 10.0
        self._initial_drift_minutes = None
        self._commit_wait_started_at = 0.0
        self._commit_slipped = False
        self.wait_until = 0.0

    @staticmethod
    def _estimate_lead_seconds(
            drift_minutes: int | None,
            is_main_screen: bool = True,
            target_dt=None,
            candidate_dt=None,
    ) -> float:
        if drift_minutes is None:
            return 11.0 if is_main_screen else 12.0
        if target_dt is not None and candidate_dt is not None:
            approx_boiler = target_dt + timedelta(minutes=drift_minutes)
            h_diff = (candidate_dt.hour - approx_boiler.hour) % 24
            h_steps = min(h_diff, 24 - h_diff)
            m_diff = (candidate_dt.minute - approx_boiler.minute) % 60
            m_steps = min(m_diff, 60 - m_diff) + 1
        else:
            abs_d = abs(drift_minutes)
            h_diff = (abs_d // 60) % 24
            h_steps = min(h_diff, 24 - h_diff)
            m_rem = abs_d % 60
            m_steps = min(m_rem, 60 - m_rem) + 1
        base = 7.0 if is_main_screen else 8.0
        hour_overhead = (1.2 + 0.55 * h_steps) if h_steps > 0 else 0.0
        min_overhead = 0.55 * m_steps
        return float(min(35.0, max(9.0, round(base + hour_overhead + min_overhead, 1))))

    def start(
            self,
            is_main_screen: bool,
            wait_for_minute_boundary: bool = True,
            initial_drift_minutes: int | None = None,
    ) -> bool:
        self.reset()
        self.wait_for_minute_boundary = bool(wait_for_minute_boundary)
        self._initial_drift_minutes = int(initial_drift_minutes) if isinstance(initial_drift_minutes, int) else None
        self.lead_s = self._estimate_lead_seconds(self._initial_drift_minutes, is_main_screen)
        if self.wait_for_minute_boundary:
            self.state = "WAIT_SYNC_WINDOW"
            self.last_message = "čekám na celou minutu (:00) pro přesnou synchronizaci..."
        elif is_main_screen:
            self.state = "FIND_SEND_DOWN"
            self.last_message = "hledám stránku nastavení času..."
        else:
            self.state = "HOME_START_SEND"
            self.last_message = "vracím DOMŮ před synchronizací času..."
        return True

    def _target_for_field(self, field_name: str, target_dt) -> int:
        if field_name == "hour":
            return target_dt.hour
        if field_name == "minute":
            return target_dt.minute
        return target_dt.weekday()

    def on_live_snapshot(self, snapshot: tuple[str, str, str, str]) -> None:
        if self.state != "FIELD_EDIT_WAIT_VALUE":
            return
        title_norm = normalize_lcd_text(" ".join(snapshot[:3]))
        if title_norm != self.field_title_norm:
            self._title_mismatch_count += 1
            self._live_candidate_val = None
            self._live_candidate_count = 0
            return

        self._title_mismatch_count = 0
        if not snapshot[3].strip():
            return

        field_name, _ = self.FIELDS[self.field_index]
        val = parse_time_field(snapshot, field_name)
        if val is None:
            return

        if self._live_candidate_val == val:
            self._live_candidate_count += 1
        else:
            self._live_candidate_val = val
            self._live_candidate_count = 1
        if self._live_candidate_count >= 2:
            self._confirmed_live_val = val

    def _prepare_time_step(self, target_val: int, modulo: int) -> None:
        self._prev_step_val = self.current_val
        self._step_dir = circular_step_direction(self.current_val, target_val, modulo)
        self._live_candidate_val = None
        self._live_candidate_count = 0
        self._confirmed_live_val = None
        self._title_mismatch_count = 0
        self.press_count = 0
        self.state = "FIELD_EDIT_STEP_SEND"

    def _enter_return_home(self, outcome: str) -> None:
        self._outcome = outcome
        self.press_count = 0
        self.home_retries = 0
        self.state = "RETURN_SEND_HOME"

    def tick(
            self,
            now: float,
            is_main_screen: bool,
            stable_snapshot: tuple[str, str, str, str] | None,
            target_dt,
            edit_mode: bool = False,
    ) -> str | None:
        eff_dt = self.commit_dt if self.commit_dt is not None else target_dt

        if self.state == "WAIT_SYNC_WINDOW":
            if self.commit_dt is None:
                base_min = target_dt.replace(second=0, microsecond=0)
                candidate = base_min + timedelta(minutes=1)
                lead = self._estimate_lead_seconds(self._initial_drift_minutes, is_main_screen, target_dt, candidate)
                if (candidate - target_dt).total_seconds() < lead:
                    candidate += timedelta(minutes=1)
                    lead = self._estimate_lead_seconds(self._initial_drift_minutes, is_main_screen, target_dt,
                                                       candidate)
                self.lead_s = lead
                self.commit_dt = candidate
                wait_s = max(0, int(round((self.commit_dt - target_dt).total_seconds() - self.lead_s)))
                if wait_s > 0:
                    self.last_message = f"čekám na {self.commit_dt.strftime('%H:%M:00')} (start za ~{wait_s} s)..."
            remaining = (self.commit_dt - target_dt).total_seconds()
            if remaining > self.lead_s:
                return None
            self.press_count = 0
            if is_main_screen:
                self.state = "FIND_SEND_DOWN"
                self.last_message = f"hledám stránku nastavení času (cíl {self.commit_dt.strftime('%H:%M:00')})..."
            else:
                self.state = "HOME_START_SEND"
                self.last_message = f"vracím DOMŮ před synchronizací na {self.commit_dt.strftime('%H:%M:00')}..."
            return None

        if self.state == "HOME_START_WAIT":
            if is_main_screen:
                self.press_count = 0
                self.state = "FIND_SEND_DOWN"
                return None
            if now >= self.wait_until:
                if self.home_retries < self.MAX_HOME_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "HOME_START_SEND"
                    return None
                self.last_message = "nepodařilo se vrátit na hlavní obrazovku před synchronizací času."
                self.reset()
                return "aborted"

        elif self.state == "FIND_WAIT_PAGE":
            if edit_mode:
                self.last_message = (
                    "neočekávaný editační režim při synchronizaci času — bezpečně ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_find_snap
                    and now >= self._step_sent_at + 0.35
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if stable_snapshot is not None and is_time_setup_page(stable_snapshot):
                self._submenu_enter_prev_snap = stable_snapshot
                self.field_index = 0
                self.press_count = 0
                self.state = "SUBMENU_ENTER_SEND"
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_find_snap:
                self.find_same_count += 1
            elif stable_snapshot is not None:
                self.find_same_count = 0
                self._last_find_snap = stable_snapshot
                self.find_steps += 1
            else:
                self.find_same_count += 1

            if (
                    (self.find_steps > 1 and is_main_screen)
                    or self.find_same_count >= 3
                    or self.find_steps >= self.MAX_FIND_STEPS
            ):
                self.last_message = f"stránka nastavení času nebyla v menu nalezena ({self.find_steps} stránek)."
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self.press_count = 0
            self.state = "FIND_SEND_DOWN"
            return None

        elif self.state == "SUBMENU_ENTER_WAIT":
            if edit_mode:
                self.last_message = (
                    "neočekávaný editační režim při synchronizaci času — bezpečně ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._submenu_enter_prev_snap
                    and now >= self._step_sent_at + 0.35
            )
            if now >= self.wait_until or early_ready:
                self.wait_until = now + 0.5
                self.state = "FIELD_INSPECT"
            return None

        elif self.state == "FIELD_INSPECT":
            if edit_mode:
                self.last_message = (
                    "neočekávaný editační režim při synchronizaci času — bezpečně ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            if stable_snapshot is None:
                if now >= self.wait_until:
                    self.last_message = "obrazovka podmenu času se nenačetla."
                    self._enter_return_home("aborted")
                return None

            field_name, modulo = self.FIELDS[self.field_index]
            target_val = self._target_for_field(field_name, eff_dt)
            cur_val = parse_time_field(stable_snapshot, field_name)

            if cur_val is None:
                if field_name == "day" and self.edited_any:
                    self.last_message = (
                        f"čas kotle synchronizován na {eff_dt.strftime('%H:%M')} "
                        "(den v týdnu nerozpoznán, ponechán)."
                    )
                    self._enter_return_home("done")
                else:
                    self.last_message = f"nepodařilo se přečíst pole '{field_name}' z displeje {stable_snapshot}."
                    self._enter_return_home("aborted")
                return None

            if cur_val == target_val:
                if self.field_index + 1 < len(self.FIELDS):
                    self._prev_field_snap = stable_snapshot
                    self._prev_field_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
                    self.press_count = 0
                    self.state = "NEXT_FIELD_SEND_UP"
                else:
                    self.last_message = (
                        f"čas kotle synchronizován na {eff_dt.strftime('%H:%M')} "
                        f"({DAY_KEYS_ORDER[eff_dt.weekday()]})."
                    )
                    self._enter_return_home("done")
                return None

            self.field_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
            self.initial_val = cur_val
            self.current_val = cur_val
            self.field_steps = 0
            self.unchanged_steps = 0
            self.reversals = 0
            self._abort_after_save = False
            self.press_count = 0
            self.state = "FIELD_EDIT_ENTER_SEND"
            return None

        elif self.state == "FIELD_EDIT_ENTER_WAIT":
            if now >= self.wait_until:
                field_name, modulo = self.FIELDS[self.field_index]
                self._prepare_time_step(self._target_for_field(field_name, eff_dt), modulo)
            return None

        elif self.state == "FIELD_EDIT_WAIT_VALUE":
            if self._title_mismatch_count >= 2:
                self.last_message = (
                    "opustila se stránka nastavení času (ENTER neaktivoval editaci), bezpečně ruším zápis."
                )
                self._enter_return_home("aborted")
                return None

            field_name, modulo = self.FIELDS[self.field_index]
            if self._confirmed_live_val is not None and self._confirmed_live_val != self._prev_step_val:
                self.current_val = self._confirmed_live_val
                self.unchanged_steps = 0
                self.edited_any = True
                target_val = self._target_for_field(field_name, eff_dt)
                if self.current_val == target_val:
                    self._abort_after_save = False
                    if (
                            field_name == "minute"
                            and self.wait_for_minute_boundary
                            and self.commit_dt is not None
                    ):
                        if target_dt > self.commit_dt + timedelta(seconds=2) and not self._commit_slipped:
                            self._commit_slipped = True
                            self.commit_dt = target_dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
                            self._prepare_time_step(self.commit_dt.minute, 60)
                            return None
                        if target_dt < self.commit_dt - timedelta(milliseconds=250):
                            self._commit_wait_started_at = now
                            self.state = "FIELD_EDIT_WAIT_COMMIT"
                            return None
                    self.press_count = 0
                    self.state = "FIELD_EDIT_SAVE_SEND"
                elif self.field_steps >= self.MAX_FIELD_STEPS:
                    self.last_message = (
                        f"pole '{field_name}' nedosáhlo cíle v limitu kroků, ruším synchronizaci bez uložení."
                    )
                    self._enter_return_home("aborted")
                else:
                    next_dir = circular_step_direction(self.current_val, target_val, modulo)
                    if self._step_dir is not None and next_dir != self._step_dir:
                        self.reversals += 1
                        if self.reversals > self.MAX_REVERSALS:
                            self.last_message = (
                                f"pole '{field_name}' osciluje kolem cíle, ruším synchronizaci bez uložení."
                            )
                            self._enter_return_home("aborted")
                            return None
                    self._prepare_time_step(target_val, modulo)
                return None

            if now >= self.wait_until:
                self.unchanged_steps += 1
                if self.unchanged_steps >= self.MAX_UNCHANGED_STEPS:
                    self.last_message = (
                        f"pole '{field_name}' nereagovalo na šipky při editaci, ruším synchronizaci bez uložení."
                    )
                    self._enter_return_home("aborted")
                else:
                    self._prepare_time_step(self._target_for_field(field_name, eff_dt), modulo)
            return None

        elif self.state == "FIELD_EDIT_WAIT_COMMIT":
            if (
                    self.commit_dt is None
                    or target_dt >= self.commit_dt - timedelta(milliseconds=250)
                    or (now - self._commit_wait_started_at) >= self.COMMIT_WAIT_TIMEOUT_S
            ):
                self.press_count = 0
                self.state = "FIELD_EDIT_SAVE_SEND"
            return None

        elif self.state == "FIELD_EDIT_SAVE_WAIT":
            if now >= self.wait_until:
                if self._abort_after_save:
                    self._enter_return_home("aborted")
                elif self.field_index + 1 < len(self.FIELDS):
                    self._prev_field_snap = stable_snapshot
                    self._prev_field_title_norm = (
                        normalize_lcd_text(" ".join(stable_snapshot[:3]))
                        if stable_snapshot is not None
                        else self.field_title_norm
                    )
                    self.press_count = 0
                    self.state = "NEXT_FIELD_SEND_UP"
                else:
                    self.last_message = (
                        f"čas kotle synchronizován na {eff_dt.strftime('%H:%M')} "
                        f"({DAY_KEYS_ORDER[eff_dt.weekday()]})."
                    )
                    self._enter_return_home("done")
            return None

        elif self.state == "NEXT_FIELD_WAIT_UP":
            if edit_mode:
                self.last_message = (
                    "neočekávaný editační režim při synchronizaci času — bezpečně ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._prev_field_snap
                    and now >= self._step_sent_at + 0.35
            )
            if now >= self.wait_until or early_ready:
                if (
                        stable_snapshot is not None
                        and self._prev_field_snap is not None
                        and self._prev_field_title_norm
                        and normalize_lcd_text(" ".join(stable_snapshot[:3])) == self._prev_field_title_norm
                        and stable_snapshot[3] != self._prev_field_snap[3]
                ):
                    self.last_message = (
                        "hodnota pole času se změnila bez přechodu na další pole — bezpečně ruším bez uložení."
                    )
                    self._enter_return_home("aborted")
                    return None
                if is_main_screen:
                    self._enter_return_home("done" if self.edited_any else "aborted")
                else:
                    self.field_index += 1
                    self.wait_until = now + 0.5
                    self.state = "FIELD_INSPECT"
            return None

        elif self.state == "RETURN_WAIT_HOME":
            if is_main_screen:
                outcome = self._outcome
                self.reset()
                return outcome
            if now >= self.wait_until:
                if self.home_retries < self.MAX_RETURN_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "RETURN_SEND_HOME"
                    return None
                outcome = self._outcome
                self.reset()
                return outcome

        return None

    def next_tx_action(self, now: float) -> tuple[str, bool] | None:
        if self.state == "HOME_START_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "HOME_START_RELEASE"
            return ("zpet", True)
        if self.state == "HOME_START_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "HOME_START_WAIT"
            return ("idle", False)

        if self.state == "FIND_SEND_DOWN":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIND_RELEASE_DOWN"
            return ("sipka_dolu", True)
        if self.state == "FIND_RELEASE_DOWN":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "FIND_WAIT_PAGE"
            return ("idle", False)

        if self.state == "SUBMENU_ENTER_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "SUBMENU_ENTER_RELEASE"
            return ("enter", True)
        if self.state == "SUBMENU_ENTER_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.SUBMENU_WAIT_S
                self.state = "SUBMENU_ENTER_WAIT"
            return ("idle", False)

        if self.state == "FIELD_EDIT_ENTER_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIELD_EDIT_ENTER_RELEASE"
            return ("enter", True)
        if self.state == "FIELD_EDIT_ENTER_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.EDIT_ENTER_WAIT_S
                self.state = "FIELD_EDIT_ENTER_WAIT"
            return ("idle", False)

        if self.state == "FIELD_EDIT_STEP_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIELD_EDIT_STEP_RELEASE"
            return (self._step_dir, True)
        if self.state == "FIELD_EDIT_STEP_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.field_steps += 1
                self.wait_until = now + self.EDIT_STEP_WAIT_S
                self.state = "FIELD_EDIT_WAIT_VALUE"
            return ("idle", False)

        if self.state == "FIELD_EDIT_SAVE_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIELD_EDIT_SAVE_RELEASE"
            return ("enter", True)
        if self.state == "FIELD_EDIT_SAVE_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.EDIT_SAVE_WAIT_S
                self.state = "FIELD_EDIT_SAVE_WAIT"
            return ("idle", False)

        if self.state == "NEXT_FIELD_SEND_UP":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "NEXT_FIELD_RELEASE_UP"
            return ("sipka_nahoru", True)
        if self.state == "NEXT_FIELD_RELEASE_UP":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.SUBMENU_WAIT_S
                self.state = "NEXT_FIELD_WAIT_UP"
            return ("idle", False)

        if self.state == "RETURN_SEND_HOME":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RETURN_RELEASE_HOME"
            return ("zpet", True)
        if self.state == "RETURN_RELEASE_HOME":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "RETURN_WAIT_HOME"
            return ("idle", False)

        return None


class ServiceMenuReadController:
    """Bezpečný stavový automat pro jednorázové načtení podmenu Servisní nastavení."""

    MAX_HOME_RETRIES = 4
    MAX_RETURN_RETRIES = 5
    MAX_FIND_STEPS = 30
    MAX_FIND_PASSES = 2
    MAX_SCAN_STEPS = 30
    PRESS_COUNT = 1
    RELEASE_COUNT = 2

    HOME_WAIT_S = 0.6
    FIND_WAIT_S = 1.1
    FIND_MIN_WAIT_S = 0.4
    ENTER_WAIT_S = 1.2

    def __init__(self) -> None:
        self.state = "IDLE"
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self.pages_visited = 0
        self.sub_same_count = 0
        self._last_snap: tuple[str, str, str, str] | None = None
        self._entry_snap: tuple[str, str, str, str] | None = None
        self._first_submenu_title_norm = ""
        self._last_title_norm = ""
        self._step_sent_at = 0.0
        self._outcome = "aborted"
        self.wait_until = 0.0
        self.last_message = ""

    @property
    def active(self) -> bool:
        return self.state != "IDLE"

    def reset(self) -> None:
        self.state = "IDLE"
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self.pages_visited = 0
        self.sub_same_count = 0
        self._last_snap = None
        self._entry_snap = None
        self._first_submenu_title_norm = ""
        self._last_title_norm = ""
        self._step_sent_at = 0.0
        self._outcome = "aborted"
        self.wait_until = 0.0

    def start(self, is_main_screen: bool) -> bool:
        self.reset()
        self.last_message = "Načítám servisní parametry..."
        if is_main_screen:
            self.state = "FIND_SERVICE_SEND"
        else:
            self.state = "HOME_START_SEND"
        return True

    def _enter_return_home(self, outcome: str) -> None:
        self._outcome = outcome
        self.press_count = 0
        self.home_retries = 0
        self.state = "RETURN_SEND_HOME"

    def tick(
            self,
            now: float,
            is_main_screen: bool,
            stable_snapshot: tuple[str, str, str, str] | None,
            on_page=None,
            edit_mode: bool = False,
    ) -> str | None:
        if self.state == "HOME_START_WAIT":
            if is_main_screen:
                self.press_count = 0
                self.state = "FIND_SERVICE_SEND"
                return None
            if now >= self.wait_until:
                if self.home_retries < self.MAX_HOME_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "HOME_START_SEND"
                    return None
                self.last_message = "Nepodařilo se vrátit na hlavní obrazovku před čtením servisního menu."
                self.reset()
                return "aborted"

        elif self.state == "FIND_SERVICE_WAIT":
            if edit_mode:
                self.last_message = (
                    "Detekován neočekávaný editační režim při čtení servisního menu — okamžitě ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if stable_snapshot is not None and is_service_menu_page(stable_snapshot):
                if on_page is not None:
                    on_page(stable_snapshot)
                self._entry_snap = stable_snapshot
                self.press_count = 0
                self.state = "ENTER_SERVICE_SEND"
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_snap:
                self.find_same_count += 1
            elif stable_snapshot is not None:
                self.find_same_count = 0
                self._last_snap = stable_snapshot
                self.find_steps += 1
            else:
                self.find_same_count += 1

            if self.find_steps > 1 and is_main_screen:
                if self.find_passes + 1 < self.MAX_FIND_PASSES:
                    self.find_passes += 1
                    self.find_steps = 0
                    self.find_same_count = 0
                    self._last_snap = stable_snapshot
                    self.press_count = 0
                    self.state = "FIND_SERVICE_SEND"
                    return None
                self.last_message = "Stránka servisního nastavení nebyla v menu nalezena."
                self.reset()
                return "aborted"

            if self.find_same_count >= 3 or self.find_steps >= self.MAX_FIND_STEPS:
                self.last_message = f"Stránka servisního nastavení nebyla nalezena ({self.find_steps} stránek)."
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self.press_count = 0
            self.state = "FIND_SERVICE_SEND"
            return None

        elif self.state == "ENTER_SERVICE_WAIT":
            if edit_mode:
                self.last_message = (
                    "Detekován neočekávaný editační režim při čtení servisního menu — okamžitě ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._entry_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if (
                    stable_snapshot is None
                    or stable_snapshot == self._entry_snap
                    or is_main_screen
                    or is_pin_prompt_page(stable_snapshot)
            ):
                self.last_message = "Servisní menu vyžaduje PIN nebo se nepodařilo otevřít."
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self._first_submenu_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
            self._last_title_norm = self._first_submenu_title_norm
            self._last_snap = stable_snapshot
            self.pages_visited = 1
            self.sub_same_count = 0
            if on_page is not None:
                on_page(stable_snapshot)
            self.press_count = 0
            self.state = "SCAN_SEND_DOWN"
            return None

        elif self.state == "SCAN_WAIT_PAGE":
            if edit_mode:
                self.last_message = (
                    "Detekován neočekávaný editační režim při čtení servisního menu — okamžitě ruším bez uložení."
                )
                self._enter_return_home("aborted")
                return None
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if is_main_screen or (stable_snapshot is not None and is_service_menu_page(stable_snapshot)):
                self.last_message = f"Načítání servisních parametrů dokončeno ({self.pages_visited} stránek)."
                if is_main_screen:
                    self.reset()
                    return "done"
                self._enter_return_home("done")
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_snap:
                self.sub_same_count += 1
            elif stable_snapshot is not None:
                cur_title_norm = normalize_lcd_text(" ".join(stable_snapshot[:3]))
                if (
                        self._last_title_norm
                        and cur_title_norm == self._last_title_norm
                        and self._last_snap is not None
                        and stable_snapshot[3] != self._last_snap[3]
                ):
                    self.last_message = (
                        "Hodnota stránky se změnila bez posunu menu (editační režim) — okamžitě ruším bez uložení."
                    )
                    self._enter_return_home("aborted")
                    return None
                if (
                        self.pages_visited >= 2
                        and self._first_submenu_title_norm
                        and cur_title_norm == self._first_submenu_title_norm
                ):
                    self.last_message = f"Načítání servisních parametrů dokončeno ({self.pages_visited} stránek)."
                    self._enter_return_home("done")
                    return None
                self.sub_same_count = 0
                self._last_snap = stable_snapshot
                self._last_title_norm = cur_title_norm
                self.pages_visited += 1
                if on_page is not None:
                    on_page(stable_snapshot)
            else:
                self.sub_same_count += 1

            if self.sub_same_count >= 3 or self.pages_visited >= self.MAX_SCAN_STEPS:
                self.last_message = f"Načítání servisních parametrů dokončeno ({self.pages_visited} stránek)."
                self._enter_return_home("done")
                return None

            self.press_count = 0
            self.state = "SCAN_SEND_DOWN"
            return None

        elif self.state == "RETURN_WAIT_HOME":
            if is_main_screen:
                outcome = self._outcome
                self.reset()
                return outcome
            if now >= self.wait_until:
                if self.home_retries < self.MAX_RETURN_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "RETURN_SEND_HOME"
                    return None
                outcome = self._outcome
                self.reset()
                return outcome

        return None

    def next_tx_action(self, now: float) -> tuple[str, bool] | None:
        if self.state == "HOME_START_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "HOME_START_RELEASE"
            return ("zpet", True)
        if self.state == "HOME_START_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "HOME_START_WAIT"
            return ("idle", False)

        if self.state == "FIND_SERVICE_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIND_SERVICE_RELEASE"
            return ("sipka_dolu", True)
        if self.state == "FIND_SERVICE_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "FIND_SERVICE_WAIT"
            return ("idle", False)

        if self.state == "ENTER_SERVICE_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "ENTER_SERVICE_RELEASE"
            return ("enter", True)
        if self.state == "ENTER_SERVICE_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.ENTER_WAIT_S
                self.state = "ENTER_SERVICE_WAIT"
            return ("idle", False)

        if self.state == "SCAN_SEND_DOWN":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "SCAN_RELEASE_DOWN"
            return ("sipka_dolu", True)
        if self.state == "SCAN_RELEASE_DOWN":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "SCAN_WAIT_PAGE"
            return ("idle", False)

        if self.state == "RETURN_SEND_HOME":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RETURN_RELEASE_HOME"
            return ("zpet", True)
        if self.state == "RETURN_RELEASE_HOME":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "RETURN_WAIT_HOME"
            return ("idle", False)

        return None


class ManualControlController:
    """Bezpečný stavový automat pro ruční ovládání kotle (podavač, ventilátor, čerpadlo ÚT, otáčky %)."""

    PRESS_COUNT = 1
    RELEASE_COUNT = 2
    MAX_HOME_RETRIES = 3
    MAX_RETURN_RETRIES = 4
    MAX_EXIT_RETRIES = 3
    MAX_FIND_STEPS = 25
    MAX_FIND_PASSES = 2
    MAX_FAN_STEPS = 95
    MAX_UNCHANGED_STEPS = 2
    MAX_REVERSALS = 1

    HOME_WAIT_S = 0.6
    FIND_WAIT_S = 1.1
    FIND_MIN_WAIT_S = 0.4
    ENTER_WAIT_S = 1.5
    ENTER_SETTLE_S = 0.25
    EXIT_WAIT_S = 1.5
    TOGGLE_WAIT_S = 1.5
    FAN_STEP_WAIT_S = 1.0
    FAN_STEP_MIN_WAIT_S = 0.15

    DEVICES: dict[str, tuple[str, int, str]] = {
        "feeder": ("zap_vyp", STATUS_BIT_FEEDER, "podavač"),
        "fan": ("zpet", STATUS_BIT_FAN, "ventilátor"),
        "pump": ("zmena_rezimu", STATUS_BIT_CH_PUMP, "čerpadlo ÚT"),
    }
    DEVICE_KEYS: dict[str, str] = {
        "feeder": "rucni_podavac",
        "fan": "rucni_ventilator",
        "pump": "rucni_cerpadlo",
    }

    def __init__(self) -> None:
        self.state = "IDLE"
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.exit_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self._last_find_snap: tuple[str, str, str, str] | None = None
        self._step_sent_at = 0.0
        self._enter_confirmed_at: float | None = None
        self._toggle_btn: str | None = None
        self._toggle_bit = 0
        self._toggle_target_on = False
        self._toggle_label = ""
        self.initial_pct: int | None = None
        self.current_pct: int | None = None
        self.target_pct: int | None = None
        self.final_fan_pct: int | None = None
        self._prev_step_pct: int | None = None
        self._step_dir: str | None = None
        self._live_candidate_pct: int | None = None
        self._live_candidate_count = 0
        self._confirmed_live_pct: int | None = None
        self.fan_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._outcome = "aborted"
        self.wait_until = 0.0
        self.last_message = ""
        self.last_target_key: str | None = None

    @property
    def active(self) -> bool:
        return self.state != "IDLE"

    def reset(self) -> None:
        self.state = "IDLE"
        self.press_count = 0
        self.release_count = 0
        self.home_retries = 0
        self.exit_retries = 0
        self.find_steps = 0
        self.find_passes = 0
        self.find_same_count = 0
        self._last_find_snap = None
        self._step_sent_at = 0.0
        self._enter_confirmed_at = None
        self._toggle_btn = None
        self._toggle_bit = 0
        self._toggle_target_on = False
        self._toggle_label = ""
        self.initial_pct = None
        self.current_pct = None
        self.target_pct = None
        self._prev_step_pct = None
        self._step_dir = None
        self._live_candidate_pct = None
        self._live_candidate_count = 0
        self._confirmed_live_pct = None
        self.fan_steps = 0
        self.unchanged_steps = 0
        self.reversals = 0
        self._outcome = "aborted"
        self.wait_until = 0.0

    def start_mode(
            self,
            enable: bool,
            is_main_screen: bool,
            stable_snapshot: tuple[str, str, str, str] | None,
            edit_mode: bool,
    ) -> bool:
        self.reset()
        self.final_fan_pct = None
        self.last_target_key = "rucni_ovladani"
        on_manual_page = stable_snapshot is not None and is_manual_control_page(stable_snapshot)
        if enable:
            if on_manual_page and edit_mode:
                self.last_message = "ruční ovládání je již aktivní."
                return False
            if on_manual_page and not edit_mode:
                self.last_message = "aktivuji ruční ovládání..."
                self.state = "ENTER_SEND"
            elif is_main_screen:
                self.last_message = "hledám stránku ručního ovládání..."
                self.state = "FIND_SEND_DOWN"
            else:
                self.last_message = "vracím DOMŮ před aktivací ručního ovládání..."
                self.state = "HOME_START_SEND"
            return True

        if is_main_screen:
            self.last_message = "ruční ovládání je již vypnuté."
            return False
        if edit_mode:
            # Nikdy neposílat 'zpet' v zeleném režimu (tlačítko 'zpet' přepíná ventilátor!)
            self.last_message = "ukončuji ruční ovládání (OK)..."
            self.state = "EXIT_SEND_ENTER"
        else:
            self.last_message = "vracím na hlavní obrazovku..."
            self._enter_return_home("done")
        return True

    def start_toggle(
            self,
            device: str,
            target_on: bool,
            in_manual_mode: bool,
            status_byte: int,
    ) -> bool:
        self.reset()
        self.final_fan_pct = None
        info = self.DEVICES.get(device)
        if info is None:
            self.last_target_key = None
            self.last_message = f"neznámé ruční zařízení '{device}'."
            return False
        btn_name, bit, label = info
        self.last_target_key = self.DEVICE_KEYS[device]
        if not in_manual_mode:
            self.last_message = "ruční ovládání není aktivní."
            return False
        cur_on = bool(status_byte & bit)
        if cur_on == bool(target_on):
            st_txt = "zapnutý" if target_on else "vypnutý"
            self.last_message = f"ruční {label} je již {st_txt}."
            return False
        self._toggle_btn = btn_name
        self._toggle_bit = bit
        self._toggle_target_on = bool(target_on)
        self._toggle_label = label
        self.last_message = f"přepínám ruční {label}..."
        self.state = "TOGGLE_SEND"
        return True

    def start_fan_speed(
            self,
            target_pct: int,
            in_manual_mode: bool,
            status_byte: int,
            snapshot: tuple[str, str, str, str] | None,
    ) -> bool:
        self.reset()
        self.final_fan_pct = None
        self.last_target_key = "rucni_otacky_ventilatoru"
        if not in_manual_mode:
            self.last_message = "ruční ovládání není aktivní."
            return False
        if not (status_byte & STATUS_BIT_FAN):
            self.last_message = "ventilátor není v ručním režimu zapnutý."
            return False
        if not isinstance(target_pct, int) or not (10 <= target_pct <= 100):
            self.last_message = f"cílové otáčky {target_pct} % jsou mimo rozsah 10..100 %."
            return False
        cur_pct = parse_manual_fan_speed(snapshot) if snapshot is not None else None
        if cur_pct is None:
            self.last_message = "aktuální otáčky ventilátoru se z displeje nepodařilo přečíst."
            return False
        self.initial_pct = cur_pct
        self.current_pct = cur_pct
        self.target_pct = target_pct
        self.final_fan_pct = cur_pct
        if cur_pct == target_pct:
            self.last_message = f"otáčky ventilátoru jsou již {cur_pct} %."
            return False
        self.last_message = f"nastavuji ruční otáčky ventilátoru {cur_pct} % -> {target_pct} %..."
        self._prepare_fan_step()
        return True

    def _prepare_fan_step(self) -> None:
        self._prev_step_pct = self.current_pct
        self._step_dir = "sipka_nahoru" if self.target_pct > self.current_pct else "sipka_dolu"
        self._live_candidate_pct = None
        self._live_candidate_count = 0
        self._confirmed_live_pct = None
        self.press_count = 0
        self.state = "FAN_STEP_SEND"

    def _enter_return_home(self, outcome: str) -> None:
        self._outcome = outcome
        self.press_count = 0
        self.home_retries = 0
        self.state = "RETURN_SEND_HOME"

    def on_live_snapshot(self, snapshot: tuple[str, str, str, str], edit_mode: bool = True) -> None:
        if self.state != "FAN_STEP_WAIT" or not edit_mode:
            return
        pct = parse_manual_fan_speed(snapshot)
        if pct is None:
            return
        if self._live_candidate_pct == pct:
            self._live_candidate_count += 1
        else:
            self._live_candidate_pct = pct
            self._live_candidate_count = 1
        if self._live_candidate_count >= 2:
            self._confirmed_live_pct = pct

    def tick(
            self,
            now: float,
            is_main_screen: bool,
            stable_snapshot: tuple[str, str, str, str] | None,
            edit_mode: bool,
            status_byte: int,
    ) -> str | None:
        if self.state == "HOME_START_WAIT":
            if is_main_screen:
                self.press_count = 0
                self.state = "FIND_SEND_DOWN"
                return None
            if now >= self.wait_until:
                if edit_mode:
                    self.last_message = "neočekávaný editační režim před vstupem do ručního ovládání — ruším."
                    self.reset()
                    return "aborted"
                if self.home_retries < self.MAX_HOME_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "HOME_START_SEND"
                    return None
                self.last_message = "nepodařilo se vrátit na hlavní obrazovku před aktivací ručního ovládání."
                self.reset()
                return "aborted"
            return None

        elif self.state == "FIND_WAIT_PAGE":
            on_manual_page = stable_snapshot is not None and is_manual_control_page(stable_snapshot)
            if edit_mode and not on_manual_page:
                self.last_message = "neočekávaný editační režim při hledání ručního ovládání — ruším."
                self.reset()
                return "aborted"
            early_ready = (
                    stable_snapshot is not None
                    and stable_snapshot != self._last_find_snap
                    and now >= self._step_sent_at + self.FIND_MIN_WAIT_S
            )
            if not (now >= self.wait_until or early_ready):
                return None

            if on_manual_page:
                if edit_mode:
                    self.last_message = "ruční ovládání aktivováno."
                    self.reset()
                    return "done"
                self.press_count = 0
                self.state = "ENTER_SEND"
                return None

            if stable_snapshot is not None and stable_snapshot == self._last_find_snap:
                self.find_same_count += 1
            elif stable_snapshot is not None:
                self.find_same_count = 0
                self._last_find_snap = stable_snapshot
                self.find_steps += 1
            else:
                self.find_same_count += 1

            if self.find_steps > 1 and is_main_screen:
                if self.find_passes + 1 < self.MAX_FIND_PASSES:
                    self.find_passes += 1
                    self.find_steps = 0
                    self.find_same_count = 0
                    self._last_find_snap = stable_snapshot
                    self.press_count = 0
                    self.state = "FIND_SEND_DOWN"
                    return None
                self.last_message = (
                    f"stránka ručního ovládání nebyla nalezena ({self.find_passes + 1} průchody)."
                )
                self.reset()
                return "aborted"

            if self.find_same_count >= 3 or self.find_steps >= self.MAX_FIND_STEPS:
                self.last_message = f"stránka ručního ovládání nebyla nalezena ({self.find_steps} stránek)."
                if is_main_screen:
                    self.reset()
                    return "aborted"
                self._enter_return_home("aborted")
                return None

            self.press_count = 0
            self.state = "FIND_SEND_DOWN"
            return None

        elif self.state == "ENTER_WAIT":
            if edit_mode and (stable_snapshot is None or is_manual_control_page(stable_snapshot)):
                if self._enter_confirmed_at is None:
                    self._enter_confirmed_at = now
                if now >= self._enter_confirmed_at + self.ENTER_SETTLE_S:
                    self.last_message = "ruční ovládání aktivováno."
                    self.reset()
                    return "done"
                return None
            if self._enter_confirmed_at is None and now >= self.wait_until:
                self.last_message = "nepodařilo se aktivovat ruční ovládání (ENTER neaktivoval režim)."
                self._enter_return_home("aborted")
            return None

        elif self.state == "EXIT_WAIT_ENTER":
            if not edit_mode:
                self.last_message = "ruční ovládání ukončeno."
                if is_main_screen:
                    self.reset()
                    return "done"
                self._enter_return_home("done")
                return None
            if now >= self.wait_until:
                if self.exit_retries < self.MAX_EXIT_RETRIES:
                    self.exit_retries += 1
                    self.press_count = 0
                    self.state = "EXIT_SEND_ENTER"
                    return None
                # Nikdy neposílat 'zpet', dokud je aktivní edit_mode!
                self.last_message = "nepodařilo se ukončit ruční ovládání (režim zůstal aktivní)."
                self.reset()
                return "aborted"
            return None

        elif self.state == "RETURN_WAIT_HOME":
            if is_main_screen:
                outcome = self._outcome
                self.reset()
                return outcome
            if now >= self.wait_until:
                if edit_mode:
                    self.last_message = "ruční ovládání zůstalo aktivní při návratu domů."
                    self.reset()
                    return "aborted"
                if self.home_retries < self.MAX_RETURN_RETRIES:
                    self.home_retries += 1
                    self.press_count = 0
                    self.state = "RETURN_SEND_HOME"
                    return None
                outcome = self._outcome
                self.reset()
                return outcome
            return None

        elif self.state == "TOGGLE_WAIT":
            if not edit_mode or (stable_snapshot is not None and not is_manual_control_page(stable_snapshot)):
                self.last_message = "ruční ovládání bylo ukončeno během přepínání."
                self.reset()
                return "aborted"
            if bool(status_byte & self._toggle_bit) == self._toggle_target_on:
                st_txt = "zapnut" if self._toggle_target_on else "vypnut"
                self.last_message = f"ruční {self._toggle_label} {st_txt}."
                self.reset()
                return "done"
            if now >= self.wait_until:
                self.last_message = f"ruční {self._toggle_label} nereagoval na přepnutí."
                self.reset()
                return "aborted"
            return None

        elif self.state == "FAN_STEP_WAIT":
            if (
                    not edit_mode
                    or not (status_byte & STATUS_BIT_FAN)
                    or (stable_snapshot is not None and not is_manual_control_page(stable_snapshot))
            ):
                self.last_message = "ventilátor nebo ruční ovládání bylo vypnuto během změny otáček."
                self.reset()
                return "aborted"
            if (
                    self._confirmed_live_pct is not None
                    and self._confirmed_live_pct != self._prev_step_pct
                    and now >= self._step_sent_at + self.FAN_STEP_MIN_WAIT_S
            ):
                new_pct = self._confirmed_live_pct
                self.current_pct = new_pct
                self.final_fan_pct = new_pct
                self.unchanged_steps = 0
                if new_pct == self.target_pct:
                    self.last_message = f"ruční otáčky ventilátoru nastaveny na {new_pct} %."
                    self.reset()
                    return "done"
                crossed = (
                        (self._step_dir == "sipka_nahoru" and new_pct > self.target_pct)
                        or (self._step_dir == "sipka_dolu" and new_pct < self.target_pct)
                )
                if crossed:
                    self.reversals += 1
                    if self.reversals > self.MAX_REVERSALS:
                        self.last_message = f"ruční otáčky ventilátoru nastaveny na {new_pct} %."
                        self.reset()
                        return "done"
                if self.fan_steps >= self.MAX_FAN_STEPS:
                    self.last_message = f"dosažen limit kroků, otáčky ventilátoru jsou {new_pct} %."
                    self.reset()
                    return "done"
                self._prepare_fan_step()
                return None

            if now >= self.wait_until:
                self.unchanged_steps += 1
                if self.unchanged_steps >= self.MAX_UNCHANGED_STEPS:
                    self.final_fan_pct = self.current_pct
                    self.last_message = f"dosažen limit otáček ventilátoru ({self.current_pct} %)."
                    self.reset()
                    return "done"
                self._prepare_fan_step()
            return None

        return None

    def next_tx_action(self, now: float) -> tuple[str, bool] | None:
        if self.state == "HOME_START_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "HOME_START_RELEASE"
            return ("zpet", True)
        if self.state == "HOME_START_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "HOME_START_WAIT"
            return ("idle", False)

        if self.state == "FIND_SEND_DOWN":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FIND_RELEASE_DOWN"
            return ("sipka_dolu", True)
        if self.state == "FIND_RELEASE_DOWN":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._step_sent_at = now
                self.wait_until = now + self.FIND_WAIT_S
                self.state = "FIND_WAIT_PAGE"
            return ("idle", False)

        if self.state == "ENTER_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "ENTER_RELEASE"
            return ("enter", True)
        if self.state == "ENTER_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self._enter_confirmed_at = None
                self.wait_until = now + self.ENTER_WAIT_S
                self.state = "ENTER_WAIT"
            return ("idle", False)

        if self.state == "EXIT_SEND_ENTER":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "EXIT_RELEASE_ENTER"
            return ("enter", True)
        if self.state == "EXIT_RELEASE_ENTER":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.EXIT_WAIT_S
                self.state = "EXIT_WAIT_ENTER"
            return ("idle", False)

        if self.state == "RETURN_SEND_HOME":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "RETURN_RELEASE_HOME"
            return ("zpet", True)
        if self.state == "RETURN_RELEASE_HOME":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.HOME_WAIT_S
                self.state = "RETURN_WAIT_HOME"
            return ("idle", False)

        if self.state == "TOGGLE_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "TOGGLE_RELEASE"
            return (self._toggle_btn, True)
        if self.state == "TOGGLE_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.wait_until = now + self.TOGGLE_WAIT_S
                self.state = "TOGGLE_WAIT"
            return ("idle", False)

        if self.state == "FAN_STEP_SEND":
            self.press_count += 1
            if self.press_count >= self.PRESS_COUNT:
                self.release_count = 0
                self.state = "FAN_STEP_RELEASE"
            return (self._step_dir, True)
        if self.state == "FAN_STEP_RELEASE":
            self.release_count += 1
            if self.release_count >= self.RELEASE_COUNT:
                self.fan_steps += 1
                self._step_sent_at = now
                self.wait_until = now + self.FAN_STEP_WAIT_S
                self.state = "FAN_STEP_WAIT"
            return ("idle", False)

        return None


from boiler_logic import (  # noqa: E402
    DAY_KEYS_ORDER,
    MENU_SEARCH_UP_PARAMS,
    SERVICE_MENU_SEARCH_UP_PARAMS,
    circular_step_direction,
    extract_editable_param_value,
    get_writable_param_spec,
    is_manual_control_page,
    is_pin_prompt_page,
    is_service_menu_page,
    is_time_setup_page,
    parse_manual_fan_speed,
    parse_menu_values,
    parse_time_field,
)
