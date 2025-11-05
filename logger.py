from datetime import datetime
import os
import sys
import threading
import time
import helpers.input_helper as input_helper
import helpers.serial_helper as serial_helper

# List of all valid keys expected from the sensor
valid_keys = [
    "PC0.1", "PC0.3", "PC0.5", "PC1.0", "PC2.5", "PC5.0", "PC10",
    "PM0.1", "PM0.3", "PM0.5", "PM1.0", "PM2.5", "PM5.0", "PM10",
    "TEMP", "HUMID", "VOCAQI"
]

# Constants
EXIT_COMMAND = "\x03"  # Ctrl-C
LOG_DIR = "/media/particulatepi/data/PMoutputData/logs"
RAW_OUTPUT_TEMPLATE = "/media/particulatepi/data/PMoutputData/BOX_PMS5003st_sn{}_1Min.txt"

def serial_thread(port_name, thread_id):
    serial_con = serial_helper.open_port(port_name)
    serial_num = ""
    file_name = ""
    next_log_time = time.time()
    raw_update_time = time.time()
    averaged_values_buffer = []

    while True:
        if serial_con.in_waiting:
            line = serial_helper.read_line(serial_con)
            print(line)

            tokens = line.split(',')
            serial_values = tokens
            parsed_values = {}

            # Extract serial number
            if not serial_num and len(serial_values) >= 29:
                serial_num = serial_values[-1] if len(serial_values) == 43 else serial_values[-2]
                print("Found serial number:", serial_num)

                now = datetime.now()
                timestamp = now.astimezone().strftime("%m%d%y-%H%M%S")
                file_name = os.path.join(LOG_DIR, f"{serial_num}-{timestamp}.csv")

                os.makedirs(LOG_DIR, exist_ok=True)
                with open(file_name, "a") as f:
                    f.write("Name,Time,PC0.1,PC0.3,PC0.5,PC1.0,PC2.5,PC5.0,PC10,"
                            "PM0.1,PM0.3,PM0.5,PM1.0,PM2.5,PM5.0,PM10,Temp,RH,VOC\n")

            # Parse values from the line
            for i, key in enumerate(serial_values):
                if key in valid_keys:
                    try:
                        parsed_values[key] = float(serial_values[i + 1])
                    except (IndexError, ValueError):
                        continue

            # Write raw 10-second log
            if time.time() >= next_log_time:
                next_log_time += 10
                now = datetime.now()
                time_str = now.astimezone().strftime("%Y-%m-%d %H:%M:%S.%f")
                timezone = now.astimezone().strftime("%Z")
                if timezone.startswith("Pacific Day"):
                    timezone = "PDT"

                required_keys = [
                    "PC0.1", "PC0.3", "PC0.5", "PC1.0", "PC2.5", "PC5.0", "PC10",
                    "PM0.1", "PM0.3", "PM0.5", "PM1.0", "PM2.5", "PM5.0", "PM10"
                ]
                has_temp_data = all(k in parsed_values for k in ["TEMP", "HUMID", "VOCAQI"])
                has_required_data = all(k in parsed_values for k in required_keys)

                if has_required_data:
                    with open(file_name, "a") as f:
                        if has_temp_data:
                            f.write("{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}\n".format(
                                serial_num, time_str + " " + timezone,
                                parsed_values["PC0.1"], parsed_values["PC0.3"], parsed_values["PC0.5"],
                                parsed_values["PC1.0"], parsed_values["PC2.5"], parsed_values["PC5.0"], parsed_values["PC10"],
                                parsed_values["PM0.1"], parsed_values["PM0.3"], parsed_values["PM0.5"],
                                parsed_values["PM1.0"], parsed_values["PM2.5"], parsed_values["PM5.0"], parsed_values["PM10"],
                                parsed_values["TEMP"], parsed_values["HUMID"], parsed_values["VOCAQI"]
                            ))
                        else:
                            f.write("{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},-274,-1,-1\n".format(
                                serial_num, time_str + " " + timezone,
                                parsed_values["PC0.1"], parsed_values["PC0.3"], parsed_values["PC0.5"],
                                parsed_values["PC1.0"], parsed_values["PC2.5"], parsed_values["PC5.0"], parsed_values["PC10"],
                                parsed_values["PM0.1"], parsed_values["PM0.3"], parsed_values["PM0.5"],
                                parsed_values["PM1.0"], parsed_values["PM2.5"], parsed_values["PM5.0"], parsed_values["PM10"]
                            ))

            # Buffer values for averaging
            if len(parsed_values) in (14, 17):
                averaged_values_buffer.append(parsed_values)

            # Write integer-averaged 1-minute data
            now = time.time()
            if now >= raw_update_time and averaged_values_buffer:
                average = {}
                for key in valid_keys:
                    vals = [d[key] for d in averaged_values_buffer if key in d]
                    if vals:
                        average[key] = sum(vals) / len(vals)

                # 🔁 Integer-only output (rounded)
                values_only = [str(int(round(average.get(k, -1)))) for k in valid_keys]

                os.makedirs(os.path.dirname(RAW_OUTPUT_TEMPLATE), exist_ok=True)
                with open(RAW_OUTPUT_TEMPLATE.format(thread_id + 1), "w") as raw_file:
                    raw_file.write(",".join(values_only) + "\n")

                averaged_values_buffer = []
                raw_update_time += 60

        time.sleep(0.01)

def main():
    os.makedirs(LOG_DIR, exist_ok=True)

    ports = serial_helper.select_port()
    input_helper.input_init()
    s_threads = []

    for i, port in enumerate(ports):
        new_thread = threading.Thread(target=serial_thread, args=(port, i))
        new_thread.daemon = True
        new_thread.start()
        s_threads.append(new_thread)

    print("\nLogging output...")
    try:
        while True:
            try:
                input_str = input_helper.check_input()
            except KeyboardInterrupt:
                input_helper.input_deinit()
                sys.exit()

            if input_str == EXIT_COMMAND:
                print("Exiting...")
                break

            time.sleep(0.1)

    except KeyboardInterrupt:
        input_helper.input_deinit()

if __name__ == '__main__':
    main()
