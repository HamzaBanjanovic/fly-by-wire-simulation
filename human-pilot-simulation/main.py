import math
import os
import asyncio
import random
import sys
import csv

from itertools import cycle # for the mode iterations
import pygame

#--------------------------------------------------------------------
IN_BROWSER = sys.platform == "emscripten"
USE_RLE = IN_BROWSER

BROWSER_WIDTH = 1120
SCREEN_WIDTH = BROWSER_WIDTH if IN_BROWSER else 1200
SCREEN_HEIGHT = SCREEN_WIDTH * 9 // 16
SCALE = SCREEN_WIDTH / 1200

def scaled(number):
    return round(number * SCALE)

SHOW_FPS = False

#Where the jet's center of mass sits in the image, as a fraction of the
#image's width and height, measured from the top-left corner. Those numbers
#are estimated from the image

CENTER_OF_MASS_RATIO_X = 0.47
CENTER_OF_MASS_RATIO_Y = 0.77

CRASH_ANGLE = 1.05

MAX_STICK_TRAVEL_PX = SCREEN_HEIGHT * 0.4 # How far the mouse moves from center to its -1 or +1 position of the stick
LEAD_JET_DISTANCE = 0.67 * SCREEN_HEIGHT

TARGET_ALIGNMENT_TOLERANCE = math.radians(2) #degrees to radians, switched to 2 because when the jet's movement is bound because of high a, doing nothing gets you a high score

DT = 1/240 # 1 / ((60 frames per second) * (4 repetitions per frame cuz otherwise its too slow)) -> frame and frame cancel and 1/s becomes s so 1/240s   TIME PER ONE OF THE 4 STEPS
U = 3

LAG_STEP_MS = 50

TEXT_CACHE = {}

LAYER_SPEEDS = {
    "01_sky.png" : 0,
    "02_sun.png" : 0,
    "03_clouds_high.png" : 7.5,
    "04_mountains_far.png" : 18,
    "05_clouds_mid.png" : 30,
    "06_mountains_near.png" : 45,
    "07a_hills_back.png" : 75,
    "07b_hills_middle.png" : 108,
    "07c_hills_front.png" : 150,
    "08_clouds_front.png" : 37.5
}

PILOT_MODE_LABELS = {
    "unassisted" : "Unassisted",
    "pid" : "Assisted - PID",
    "pd_hold" : "Assisted - PD + hold",
    "pd_scaled" : "Assisted - PD scaled for a + hold",
    "autopilot" : "Autopilot"
}

GAME_MODE_LABELS = {
    "freeflight" : "Freeflight",
    "ladder" : "Ladder",
    "lead" : "Lead"
}

KEY_PRESSED_TO_PILOT_MODE = {
    pygame.K_1:"unassisted", 
    pygame.K_KP1:"unassisted", 
    pygame.K_2:"pid", 
    pygame.K_KP2:"pid", 
    pygame.K_3:"pd_hold", 
    pygame.K_KP3:"pd_hold", 
    pygame.K_4:"pd_scaled", 
    pygame.K_KP4:"pd_scaled", 
    pygame.K_5:"autopilot", 
    pygame.K_KP5:"autopilot"}

LADDER_START_A = 0.2

LAG = 100
LEAD_A = 0.3

ODD_PLAYER_RUNS = [
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("lead",   "pd_scaled",  0,   LEAD_A),
    ("lead",   "unassisted", 0,   LEAD_A),
    ("lead",   "unassisted", 0,   LEAD_A),
    ("lead",   "unassisted", LAG, LEAD_A),
    ("lead",   "pd_scaled",  0,   LEAD_A),
    ("lead",   "pd_scaled",  LAG, LEAD_A),
    ("lead",   "pd_scaled",  0,   5),
]

EVEN_PLAYER_RUNS = [
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("ladder", "unassisted", LAG, LADDER_START_A),
    ("ladder", "unassisted", 0,   LADDER_START_A),
    ("lead",   "pd_scaled",  0,   LEAD_A),
    ("lead",   "unassisted", 0,   LEAD_A),
    ("lead",   "pd_scaled",  0,   5),
    ("lead",   "pd_scaled",  LAG, LEAD_A),
    ("lead",   "pd_scaled",  0,   LEAD_A),
    ("lead",   "unassisted", LAG, LEAD_A),
    ("lead",   "unassisted", 0,   LEAD_A),
]

current_folder = os.path.dirname(os.path.abspath(__file__))

ROTATION_CACHE = {}

FAR_LAYERS = ["01_sky.png", "02_sun.png", "03_clouds_high.png"]
NEAR_LAYERS = ["04_mountains_far.png", "05_clouds_mid.png", "06_mountains_near.png", "07a_hills_back.png", "07b_hills_middle.png", "07c_hills_front.png", "08_clouds_front.png"]

#-----------------------------------


def read_stick(mouse_y):        
    stick = (SCREEN_HEIGHT/2 - mouse_y)/(MAX_STICK_TRAVEL_PX) # distance from the center divided by a certain percentage of the screen, so when it exceedes it we can cap it at 1
    stick = max(-1, min(stick, 1))
    return stick
def draw_stick_bar(screen, stick):
    capped_stick_bar = SCREEN_HEIGHT//2-stick*(MAX_STICK_TRAVEL_PX) # derived formula from the for 'stick', taking in the capped values of the stick to cap those controls, since the rectangles need the TOP/BOTTTOM position of the rectangle 
    

    # CLEAN UP THIS PART KASNIJE

    pygame.draw.rect(screen, (45, 55, 70), (scaled(50),SCREEN_HEIGHT//2-(MAX_STICK_TRAVEL_PX),scaled(34),-2*(SCREEN_HEIGHT*0.5-(SCREEN_HEIGHT//2+(MAX_STICK_TRAVEL_PX)))))
    if stick > 0: # Draw rectangles that are used for visualising the pilots push         
        pygame.draw.rect(screen, (210, 185, 140), (scaled(50),capped_stick_bar,scaled(34),SCREEN_HEIGHT*0.5 - capped_stick_bar))
    else:        
        pygame.draw.rect(screen, (210, 185, 140), (scaled(50),SCREEN_HEIGHT*0.5,scaled(34),-(SCREEN_HEIGHT*0.5-capped_stick_bar)))

def get_stick_command(last_command, target, step_size=4):   #you cannot tepeort stick from 0 to 0.75 instantly
    command = last_command
    if target > last_command:
        command = last_command + step_size * DT # Why specifically the "4 * DT"? That means it will take 60 * (4 / 240) seconds = 1 second to move 1 radian(its outside the physics loop since real jets refresh fbw 40-80 times a second). Thats some middle ground thats not too fast or too slow. The math behind is such a headache I am yet to understand it, was made with AI assistance, gotta add it to my maturski tho
        if command > target:
            command = target
    elif target < last_command:
        command = last_command - step_size * DT
        if command < target:
            command = target
    return command


#AT MOST DT = AT MOST 1 RAD/S

def make_target(stick, a): # CLEAN UPPP
        # 0.75 is just an eyeball, max angle, which is 1.05 minus the max gust of wind possible minus a little more just in case, and if the stick cant go firther its capped as -> to find value for a for which 0.75 is the exact max hold according to 0.5*U/a we have 0.75=0.5*U/a -> 0.75=1.5/a -> a = 2 so for all values less than two, they think they can do an angle higher than tha so we limit them since the deep stall/crash angle is 1.05 and we dont want them to get close to there and be vulnerable to the wind
        # max for a target is 0.5 * U / a derived from: alpha= a*theta + u   -> say max_theta is positive -> 0 = a * max_theta - 3 -> a * max_theta = U since U is capped at 3, target has to be capped at a certain value too. 
        # stick = 1    ->    max target 
        # the min() part just takes whatever is smaller, the sticks current push or the maximum push and uses that since we cannot exceede the max push
        # make sure the target is proportional to the stick, so when stick is max which is 100% = 1 only then it shows the full target, so it does not get to the max target halfway through the stick
    return (abs(stick)/stick)*min(abs(stick * 0.75), 0.5 * U / a) if stick != 0 else 0

def make_max_target(a): 
    return min(0.75, 0.5 * U / a)

def pilot_push(pilot_mode, target, theta, omega, a, game_mode, I=0, stick=0, lead_angle=0):
    if pilot_mode == "unassisted":                       
        u = 3*stick
        
    elif pilot_mode == "pid":        
        u = 10*(target - theta) - 3*omega + 2 * I   # Implementing classical PID. Regular PD does NOT work since the plane stabilises at the wrong position because of the additional push of the a*theta. alpha = 2 * 0.3 + 10 * (0.3 - 0.3) = 0.6 while alpha = 2 * 0.375 + 10(0.3 - 0.375) = 0 so we need I to measure the addition of previous errors
    elif pilot_mode == "pd_hold":
        u = 10*(target - theta) - 3*omega - a * theta # mistake in previous versions fixed whopsiess
    elif pilot_mode == "pd_scaled": # there is no PID since the times to stabilise have proven this not to work, since it pushes AGAINST the element -a*target(which is there to be a counterpush to the a), making the plane move a more unstable angle.. might add it just as a demonstration
        u = -a*theta + (a+6)*(target-theta) - (a/3+5)*omega   # add the derivation of the (2*a+6) and (a/3+5) and the hell of the math needed for that. maybe in readme? or just upload the whole maturski i samo kazem na kojim je stranicama? idk
        # expressing it as -a*theta + (a+6)*(target-theta) - (a/3+5)*omega make it more intuitive to notice the pushback/hold and extra elemet..
        # (2*a+6)*(target - theta) - (a/3+5)*omega - a * target   ->   Kp*(target - theta) - Kd * omega    -> when putting an equivalent to this part I made in Colab
    elif pilot_mode == "autopilot":
        if game_mode == "freeflight" or game_mode == "ladder":
            u = -a*theta + (a+6)*(0-theta) - (a/3+5)*omega
        elif game_mode == "lead":
            u = -a*theta + (a+6)*(lead_angle-theta) - (a/3+5)*omega
    u = max(-U,min(U,u)) # bound u between U and -U
    return u



def physics_step(theta, omega, a, gust, u_used):
    alpha = a * theta + gust + u_used # acceleration proportional to the angle, with the random gusts added and the pilot/computer input
    omega = omega + alpha * DT # speed of rotation infleunced by the push meaning alpha
    theta = theta + omega * DT  # current angle influenced by the sum of all previous speeds
    return theta, omega

def get_image(image_file_name, transparent=True):
    # Load the jet image from the same folder as the script so its accessed no matter from which place the python runs from
    image_path = os.path.join(current_folder, image_file_name)
    image = pygame.image.load(image_path)
    if transparent:
        return image.convert_alpha()
    return image.convert()

def draw_text(text, font, text_col, x_center, y_center, screen):
    key = (text, font, text_col)
    if key not in TEXT_CACHE:
        if len(TEXT_CACHE) > 300:
            TEXT_CACHE.clear()
        TEXT_CACHE[key] = font.render(text, True, text_col) # renders it as usual, but only if it hasnt been seen before  -  convert it into an image, images are surfaces, they are like unsticked stickers so they cant be assinged a position, and rect's are like borders you place before placing that sticker
    img = TEXT_CACHE[key] 
    rect = img.get_rect(center=(x_center,y_center)) # set the center to be our deisred values. The values for rect.x and rect.y shift with it, so they are the top-left position values with our desired center, so its all good 
    screen.blit(img, (rect.x,rect.y)) # position the image, using the top-left point with our center placed correctly

def draw_text_with_shadow(text, font, text_col, x_center, y_center, screen):
    draw_text(text, font, (0,0,0), x_center+scaled(2), y_center+scaled(2), screen) # shadow
    draw_text(text, font, text_col, x_center, y_center, screen)

def draw_transparent_rect(x_center, y_center, width, height, color_with_transparency, screen, radius=0):
    rectangle_surface = pygame.Surface((width, height), pygame.SRCALPHA) # ensure it can be transparent with SRCALPHA 
    pygame.draw.rect(rectangle_surface, color_with_transparency, (0,0,width, height), border_radius=radius)
    rect = rectangle_surface.get_rect(center=(x_center,y_center)) # center the rect position
    screen.blit(rectangle_surface, (rect.x,rect.y))

def add_run_to_csv(player_name, game_mode, attempt_count, pilot_mode, lag, a, flight_time, time_on_target, stick_reversals,stick_travel_total, aim_error_average, crashes, CH_rating): # Adding this so I can create a mini research    
    csv_path = os.path.join(current_folder, "player_runs.csv")
    row = [player_name, game_mode, attempt_count, pilot_mode, lag, a, flight_time, time_on_target, stick_reversals,stick_travel_total,aim_error_average, crashes,  CH_rating] # Cooper-Harper rating scale, scale for rating the difficulty or handling an aircraft - only after the lead jet mode
    while True:
        try:
            file_is_empty = (not os.path.exists(csv_path)) or (os.path.getsize(csv_path) == 0) # either it stops at it not existing or if it exists checks if empty
            with open(csv_path, "a", newline="") as csv_file:        
                writer = csv.writer(csv_file)        
                if file_is_empty:
                    writer.writerow(["Player name", "Game mode", "Attempt count (per player)", "Pilot mode", "Lag (ms)", "Instability coefficient 'a' ", "Flight time (s)", "Time on target (s)",  "Stick reversals","Stick travel total", "Aim error average", "Crashes","CH_rating"])
                writer.writerow(row)
            return
        except PermissionError:
            input("Can't save run: player_runs.csv is open. Close it and press Enter to retry...")

def get_latest_player_number():
    csv_path = os.path.join(current_folder, "player_runs.csv")
    last_read_player = 0
    while True:
        try:
            file_is_empty = (not os.path.exists(csv_path)) or (os.path.getsize(csv_path) == 0)
            if file_is_empty:
                return 0
            with open(csv_path, "r", newline="") as csv_file:        
                reader = csv.reader(csv_file) 
                next(reader)       
                for row in reader:
                    if int(row[0][1:]) > last_read_player:
                        last_read_player = int(row[0][1:])
                return int(last_read_player)
        except PermissionError:
            input("Can't read csv: player_runs.csv is open. Close it and press Enter to retry...")

def fetch_last_attempt(game, player_name):
    csv_path = os.path.join(current_folder, "player_runs.csv")
    last_attempt = 0
    while True:
        try:
            file_is_empty = (not os.path.exists(csv_path)) or (os.path.getsize(csv_path) == 0)
            if file_is_empty:
                return 0
            with open(csv_path, "r", newline="") as csv_file:        
                reader = csv.reader(csv_file) 
                next(reader)       
                for row in reader:
                    if row[0] == player_name and last_attempt < int(row[2]):
                        last_attempt = int(row[2])
                        
                game["attempt_count"] = last_attempt
                return

         
        except PermissionError:
            input("Can't read csv: player_runs.csv is open. Close it and press Enter to retry...")

def ask_ch_rating():
    write_out_difficulty_details()
    while True:
        answer = input("How difficult was the tracking according to the scale? : ").strip()
        if answer.isdigit() and (1 <= int(answer) <= 10):
            return answer
        print()
        print()
        print("Please enter a whole number from 1 to 10.")


def draw_start_screen(screen, game_mode, fonts, keybinds_panel_image):
    x = SCREEN_WIDTH // 2
    draw_transparent_rect(x, scaled(180), scaled(600), scaled(160), (20, 30, 50, 165), screen, radius=scaled(14)) # add this thingy parameter=value to other functions for 
    draw_text("Fly-by-wire fighter jet stabilisation", fonts["start_title"], (255, 255, 255), x, scaled(135), screen)
    draw_text(f"Mode: {GAME_MODE_LABELS[game_mode]}", fonts["message"], (255, 255, 255), x, scaled(180), screen)
    draw_text(f"press SPACE to begin", fonts["hint"], (220, 220, 220), x, scaled(225), screen)
    keybinds_rect = keybinds_panel_image.get_rect(center=(x, SCREEN_HEIGHT - scaled(80)))
    screen.blit(keybinds_panel_image, keybinds_rect)


def draw_flight_info(screen, game, fonts):
    
    if game["game_mode"] == "freeflight":
        if not game["parameters_locked"]:
            draw_text_with_shadow(f"Game mode: {GAME_MODE_LABELS[game['game_mode']]}  |  Pilot mode: {PILOT_MODE_LABELS[game['pilot_mode']]}  |  a = {game['a']:.1f}  |  {game['lag_ms']} ms lag", fonts["small"], (255,255,255), SCREEN_WIDTH//2, scaled(23), screen) 
        if game["game_state"] == "flying":
            draw_text_with_shadow(f"{game['flight_time']:.1f} s", fonts["big"], (255,255,255), SCREEN_WIDTH//2, scaled(60), screen)
    elif game["game_mode"] == "ladder":
        if not game["parameters_locked"]:
            draw_text_with_shadow(f"Game mode: {GAME_MODE_LABELS[game['game_mode']]}  |  Pilot mode: {PILOT_MODE_LABELS[game['pilot_mode']]}  |  {game['lag_ms']} ms lag", fonts["small"], (255,255,255), SCREEN_WIDTH//2, scaled(23), screen) 
        if game["game_state"] == "flying":
            draw_text_with_shadow(f"a = {game['a']:.1f}", fonts["big"], (255,255,255), SCREEN_WIDTH//2, scaled(60), screen)
            draw_text_with_shadow(f"time: {game['flight_time']:.1f} s", fonts["medium"], (255,230,240), SCREEN_WIDTH//2, scaled(104), screen)
    elif game["game_mode"] == "lead":
        if not game["parameters_locked"]:
            draw_text_with_shadow(f"Game mode: {GAME_MODE_LABELS[game['game_mode']]}  |  Pilot mode: {PILOT_MODE_LABELS[game['pilot_mode']]}  |  a = {game['a']:.1f}  |  {game['lag_ms']} ms lag", fonts["small"], (255,255,255), SCREEN_WIDTH//2, scaled(23), screen) 
        if game["game_state"] == "flying":
            draw_text_with_shadow(f"{(abs(30-game['flight_time'])):.1f} s", fonts["big"], (255,255,255), SCREEN_WIDTH//2, scaled(60), screen)
            if not game["research_mode"]:
                percent = round(100*game["time_on_target"]/game["flight_time"]) if game["flight_time"] != 0 else 0
                if game["on_target"]:
                    draw_text_with_shadow(f"on target: {percent}%", fonts["medium"], (255,205,90), SCREEN_WIDTH//2, scaled(104), screen)
                else:
                    draw_text_with_shadow(f"on target: {percent}%", fonts["medium"], (255,230,240), SCREEN_WIDTH//2, scaled(104), screen)



    

def draw_end_screen(screen, fonts, end_details):
    draw_transparent_rect(SCREEN_WIDTH//2, scaled(215), scaled(540), scaled(160), end_details["color"], screen, radius=scaled(14))
    draw_text(end_details["title"], fonts["end_title"], (255,255,255), SCREEN_WIDTH//2, scaled(175), screen)
    draw_text(end_details["message"], fonts["message"], (255,255,255), SCREEN_WIDTH//2, scaled(220), screen)
    draw_text("press SPACE to continue", fonts["hint"], (220,220,220), SCREEN_WIDTH//2, scaled(265), screen)


def get_end_details(game):
    t = game["flight_time"]
    crimson = (190, 40, 60, 175) # hehehehe fancy coloress
    emerald = (25, 135, 85, 175)
    if game["game_mode"] == "freeflight":
        return {"title" : "LOST CONTROL", "message" : f"You survived {t:.1f} s", "color" : crimson}
    elif game["game_mode"] ==  "ladder":
        return {"title" : "LOST CONTROL", "message" : f"You reached a = {game['a']:.1f}     ({t:.1f} s)", "color" : crimson} 
    elif game["game_mode"] == "lead":
        percent = round(100 * (game["time_on_target"] / 30))
        if t >= 30:
            if game["research_mode"]:
                return {"title" : "TIME'S UP!", "message" : "Run finished", "color" : emerald}
            else:
                return {"title" : "TIME'S UP!", "message" : f"On target: {percent}%  |  Crashes: {game['crashes']}", "color" : emerald}
        #else:
        #    return {"title" : "LOST CONTROL", "message" : f"Survived: {t:.1f} s | On target: {percent}%", "color" : crimson}


def get_rotated(image, angle):
    degrees = round(math.degrees(angle) * 4) / 4 # quadrubple - round - divide by 4 so it always snaps to the nearest 0.25 
    key = (image, degrees)
    if key not in ROTATION_CACHE:
        ROTATION_CACHE[key] = prepare_sprite(pygame.transform.rotate(image, degrees))
    return ROTATION_CACHE[key]


def write_out_difficulty_details():
    print()
    print()
    print("Look at the printed Cooper-Harper rating scale")
    
           
def draw_a_jet(screen, jet_image, angle, position_from_center_x, position_from_center_y, game_time=0):
    #Complications I stumbled upon: I cannot keep track of the center of mass since 
    #the image's rectangle constantly changes dimensions and they dont stay constant
    #so I had to figure out that the center of the image always has the same position
    #and that the vector from center of mass to the center of the image is ALWAYS
    #constant since its a pivot

    # Experimenting with making the plane turn around its center of mass. Complicated for some reason. 
    # Process goes like: look at original image, rotate it x degrres, position it exactly on its center 
    # of mass and copy it onto the screen. The screen fill covers the whole canvas over so many pictures
    # dont pile up on top of each other        
       
    
    jet_width = jet_image.get_width()
    jet_height = jet_image.get_height()

    center_of_mass_offset_x = CENTER_OF_MASS_RATIO_X * jet_width
    center_of_mass_offset_y = CENTER_OF_MASS_RATIO_Y * jet_height

    center_of_mass_to_image_center_x = 0.5 * jet_width - center_of_mass_offset_x
    center_of_mass_to_image_center_y = 0.5 * jet_height - center_of_mass_offset_y

    rotated_jet_image = get_rotated(jet_image, angle) # rotate the original image by the angle and store that image as the current one, turn into degrees from radians since thats what this function uses. images are in the form of surfaces
    rotated_jet_rect = rotated_jet_image.get_rect()
    rotated_jet_rect.x = SCREEN_WIDTH // 2 - rotated_jet_rect.width // 2 + center_of_mass_to_image_center_x * math.cos(angle) + center_of_mass_to_image_center_y * math.sin(angle) + position_from_center_x
    rotated_jet_rect.y = SCREEN_HEIGHT // 2 - rotated_jet_rect.height // 2 + center_of_mass_to_image_center_y * math.cos(angle) - center_of_mass_to_image_center_x * math.sin(angle) - position_from_center_y + round(scaled(6) * math.sin((game_time/4.8)*2*3.14)) # I almost up on this part cuz it didnt work.. you gotta split the main vector from the center of image to center of mass(that vector's magitude stays constant as it rotates since it goes from the center of the image itself to some point on the image) into two vectors but those two vectros also gain their own two vectors since they turn too and the x vector now has y component and y vector has x component and thats why we have two sin and cos per vector.. AI helped me with this minus and nudged me a little 
    screen.blit(rotated_jet_image, (rotated_jet_rect.x, rotated_jet_rect.y))    # image is copied onto the surface and put on a position  

def draw_gunsight(screen, gunsight_image, position_from_center_x, position_from_center_y):
    gunsight_rect = gunsight_image.get_rect()
    gunsight_rect.x = SCREEN_WIDTH // 2 + position_from_center_x - gunsight_rect.width // 2
    gunsight_rect.y = SCREEN_HEIGHT // 2 - position_from_center_y - gunsight_rect.height // 2
    screen.blit(gunsight_image, gunsight_rect)    # image is copied onto the surface and put on a position  


def draw_everything(screen, game, images, fonts):
    #screen.fill("skyblue")   
    current_far_x_pos = [layer_x(name, game["game_time"]) for name in FAR_LAYERS] # get each x position in the current frame of the far backgrounds

    if current_far_x_pos != game["last_far_x_pos"]: # check if the image has moved 
        draw_background(images["background_cache"], images["background_layers"], game["game_time"], FAR_LAYERS) # draw the current images of the FAR_LAYERS onto yet-to-be-blitted image, which gets repainted only when any of the FAR_LAYER elements has moved a whole pixel (not every single one, so that might be every few frames or so) in order to save on time, while being blitted every frame 
        game["last_far_x_pos"] = current_far_x_pos

    screen.blit(images["background_cache"], (0,0))
    draw_background(screen, images["background_layers"], game["game_time"], NEAR_LAYERS)


    
    
    
    
    if game["game_mode"] == "lead":
        if game["on_target"]:
            gunsight = images["red_gunsight"]
        else:
            gunsight = images["yellow_gunsight"]
        draw_a_jet(screen, images["lead_jet"], game["lead_angle"], LEAD_JET_DISTANCE*math.cos(game["lead_angle"]), LEAD_JET_DISTANCE*math.sin(game["lead_angle"]))
        draw_gunsight(screen, gunsight, LEAD_JET_DISTANCE*math.cos(game["theta"]), LEAD_JET_DISTANCE*math.sin(game["theta"]))
    # draw_transparent_rect(SCREEN_WIDTH//2, round(SCREEN_HEIGHT*(0.75)), SCREEN_WIDTH, SCREEN_HEIGHT*0.25, (137, 81, 41, 255), screen)       gotta add ground
    draw_a_jet(screen, images["jet"], game["theta"], 0, 0, game["game_time"])
    draw_flight_info(screen, game, fonts)
    if game["game_state"] == "flying":            
        draw_stick_bar(screen, game["stick"])
        
    elif game["game_state"] == "start":
        draw_start_screen(screen, game["game_mode"], fonts, images["keybinds_panel"])          
    elif game["game_state"] == "finished":
        draw_end_screen(screen, fonts, get_end_details(game))
    if game["parameters_locked"]:        
        parameters_locked_pixel(screen, images["background_layers"]["01_sky.png"][0])
    if SHOW_FPS:
        draw_text(f"{game['fps']:.0f} FPS", fonts["small"], (255, 255, 255), scaled(60), SCREEN_HEIGHT - scaled(20), screen) # used for optimisation might use it again
    pygame.display.flip()


 



def center_screen_in_web(): # ai helped, I didnt know how to center it
    if sys.platform == "emscripten":   # if its inside browser
        import platform # gives python acccess to the webapge my game is on
        platform.window.config.user_canvas = 1 # dont allow pybag to resize it
        platform.window.canvas.style.width = f"{SCREEN_WIDTH}px" # resize it as is here
        platform.window.canvas.style.height = f"{SCREEN_HEIGHT}px"
        platform.window.canvas.style.margin = "auto" 

def get_decreased_queue(lag_ms, queue):
    new_queue_length = get_queue_length(lag_ms)
    difference = len(queue) - new_queue_length
    for _ in range(difference):
        del queue[0]
    return queue
def get_increased_queue(lag_ms, queue):
    new_queue_length = get_queue_length(lag_ms)
    difference = new_queue_length - len(queue)
    if len(queue) != 0:
        queue = [queue[0]]*difference + queue
    else:
        queue = [0]*difference + queue
    return queue

def get_queue_length(lag_ms):
    return round(lag_ms / 1000 / DT) # # SECONDS / DT => seconds to number of steps  ->    200 / 1000 / time per one of the 4 steps = 48 meaning 200ms is equivalent of 48 steps in our game

def prepare_sprite(surface):
    if USE_RLE:
        surface.set_alpha(255, pygame.RLEACCEL) 
        # 255 so its visible, RLEACCEL = prepares the image so it skips invisible pixels,
        # copies the solid pixels straight over and only mix partly see-through (edge) ones
        # otherwise it goes through each pixel one by one unnecessarily
        # and with this it says "oh theres 500 empty pixels, skipping those" so its like a zip file
        # so RLE images are slower to modify after they are made but quicker as a blit source for which we are using it (pygame documentation https://pyga.me/docs/ref/surface.html#pygame.Surface.set_alpha)
    return surface

def get_background_layers():
    background_layers = {}
    bg_folder = os.path.join(current_folder, "backgrounds") 
    for file_name in sorted(os.listdir(bg_folder)): # sorted because os.listdir has no fixed order for some operatin systems, and they must be drawn back to front (01_, 02_, ....)
        file_path = os.path.join(bg_folder, file_name)
        raw_layer = get_image(file_path, transparent=(file_name != "01_sky.png"))
        scaled_layer = pygame.transform.scale(raw_layer, (SCREEN_WIDTH, SCREEN_HEIGHT))
        # it was hella slow in broswer so i had to cut the empty part of the image so less is drawn every single frame
        if file_name == "01_sky.png":
            background_layers[file_name] = (scaled_layer, 0) # so its file_name : (scaled_layer, 0)
        else:
            # all layers are full width so no need for handling that
            box = scaled_layer.get_bounding_rect() # gets the rect around the image ONLY where there is pixels. normal get_rect gets it around the whole image even if its half empty
            cropped_layer = prepare_sprite(scaled_layer.subsurface(box).copy()) # prepare it since we need speed; .copy() cuz without it its still connected to scaled_layer and this makes a copy
            
            

            background_layers[file_name] = (cropped_layer, box.y)
    return background_layers

def layer_x(file_name, game_time):
    return int(-(LAYER_SPEEDS[file_name]* SCALE *game_time)%SCREEN_WIDTH)

def draw_background(screen, background_layers, game_time, file_names): # Suprisingly easy to implement paralax scrolling with some images made in layers.. AI helped me with those constants for speed
    for file_name in file_names:
        layer, y = background_layers[file_name]        
        x = layer_x(file_name, game_time)
        screen.blit(layer, (x, y))
        if x > 0: # if its moved to the right needing a fill on the left
            screen.blit(layer, (x - SCREEN_WIDTH,y))
       



def calculate_phases(seed):
    random_number_maker = random.Random(seed) # Ensures every random run is the same. basically just put this random.Random(seed) with literally any number and then just take a unirofmly random number random_number_maker.uniform(0,2*pi) and it always gives the same random numbers for every player run. its like seeds in minecraft xD
    return [random_number_maker.uniform(0,2*math.pi) for _ in range(8)]
def calculate_lead_angle(phases, flight_time, a):
    return 0.9*make_max_target(max(a, 5))*(0.5668*math.sin(0.4189*flight_time + phases[0]) + 0.2519*math.sin(0.6283*flight_time + phases[1]) + 0.0907*math.sin(1.0472*flight_time + phases[2]) + 0.0463*math.sin(1.4661*flight_time + phases[3]) + 0.0187*math.sin(2.3038*flight_time + phases[4]) + 0.0134*math.sin(2.7227*flight_time + phases[5]) + 0.0078*math.sin(3.5605*flight_time + phases[6]) + 0.0043*math.sin(4.8171*flight_time + phases[7]) )




def reset_run(game): # no returning needed since it alters the game dict directly
    game["theta"] = 0.05
    game["omega"] = 0
    game["gust"] = 0
    game["I"] = 0
    game["queue"] = [0]*get_queue_length(game["lag_ms"]) 
    game["command"] = 0
    game["flight_time"] = 0
    game["lead_angle"] = 0
    game["time_on_target"] = 0
    game["on_target"] = False
    game["gust_generator_random"] = random.Random(20.06)
    game["aim_error_sum"] = 0
    game["stick_travel_total"] = 0
    game["last_stick"] = 0
    game["stick_reversals"] = 0
    game["last_stick_direction"] = 0
    game["crashes"] = 0
    if game["game_mode"] == "ladder":
        game["a"] = LADDER_START_A
    

def save_run_if_finished(game, player_name):
    if not game["just_finished"]:
        return
    game["just_finished"] = False
    if IN_BROWSER or game["game_mode"] == "freeflight" or player_name == "-":
        return
    
    game["attempt_count"] += 1
    
    
    if game["game_mode"] == "ladder":
        add_run_to_csv(player_name, GAME_MODE_LABELS[game["game_mode"]], game["attempt_count"], PILOT_MODE_LABELS[game["pilot_mode"]], game["lag_ms"], round(game["a"], 2), round(game["flight_time"], 2),"-", game["stick_reversals"],round(game["stick_travel_total"], 2) ,"-", "-", "-")
        
    elif game["game_mode"] == "lead":
        if game["pilot_mode"] == "autopilot":
            add_run_to_csv(player_name, GAME_MODE_LABELS[game["game_mode"]], game["attempt_count"],PILOT_MODE_LABELS[game["pilot_mode"]], game["lag_ms"], round(game["a"], 2), round(game["flight_time"], 2), round(game["time_on_target"], 2), game["stick_reversals"],"-",round(game["aim_error_sum"] / game["flight_time"], 5), game["crashes"], "-")
        else:
            add_run_to_csv(player_name, GAME_MODE_LABELS[game["game_mode"]], game["attempt_count"], PILOT_MODE_LABELS[game["pilot_mode"]], game["lag_ms"], round(game["a"], 2), round(game["flight_time"], 2), round(game["time_on_target"], 2), game["stick_reversals"],round(game["stick_travel_total"], 2), round(game["aim_error_sum"] / game["flight_time"], 5), game["crashes"],ask_ch_rating())
    pygame.event.clear()

def parameters_locked_pixel(screen, sky_image):
    r, g, b, _ = sky_image.get_at((4,4))
    locked_dot_color = (max(0, r - 25), max(0, g - 25), max(0, b - 25))
    pygame.draw.rect(screen, locked_dot_color, (4, 4, 3, 3))

def increase_lag(game):
    game["lag_ms"] += LAG_STEP_MS                        
    game["queue"] = get_increased_queue(game["lag_ms"], game["queue"])

def decrease_lag(game):
    game["lag_ms"] = max(0, game["lag_ms"] - LAG_STEP_MS)                        
    game["queue"] = get_decreased_queue(game["lag_ms"], game["queue"])


def load_study_run(game, runs):
    n = game["attempt_count"] + 1
    if n > len(runs):
        print("Study finished, closing the game.")
        pygame.quit()
        sys.exit()
        
    game["game_mode"], game["pilot_mode"], game["lag_ms"], game["a"] = runs[n-1]
    game["game_state"] = "start"
    reset_run(game)
    #print(f"Run {n}: {game['game_mode']}, {game['pilot_mode']}, {game['lag_ms']} ms, a = {game['a']}  -> player presses SPACE")
    print(f"Run {n} -> press SPACE")



async def main():

    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH,SCREEN_HEIGHT))
    
    
    center_screen_in_web() # This is just resizing it in web since it was over the whole screen and really hard to play:

    clock = pygame.time.Clock()


    #------------------------------------------    
    
    
    
    images = { 
        # preparing only stuff that is partially see-through 
        "jet" : pygame.transform.scale_by(get_image("jet1.png"), 0.17 * SCALE), # it never gets blitted like this since it rotates, so we RLE the rotation
        "lead_jet" : pygame.transform.scale_by(get_image("jet2.png"), 0.35 * SCALE), # same for this, RLE the rotation
        "yellow_gunsight" : prepare_sprite(pygame.transform.scale_by(get_image("gunsight_yellow.png"), SCALE)),
        "red_gunsight" : prepare_sprite(pygame.transform.scale_by(get_image("gunsight_red.png"), SCALE)),        
        "keybinds_panel" : prepare_sprite(pygame.transform.smoothscale(get_image("keybinds_start_screen.png"), (scaled(780), scaled(120)))),
        "background_layers" : get_background_layers(), # those are already RLE-d in get_background_layers()
        "background_cache" : pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT)).convert() # solid photo of the far layers(blended once cuz nothing behind it so doesnt need blending): no SRCALPHA = no see through pixels , and .convert() just speeds up the drawing cuz its like a fast copy
    }
    
    
    
    
    #-----------------------------------------------------------------------------------
    fonts = {
        "small": pygame.font.SysFont("arial", scaled(18), bold=True),
        "medium": pygame.font.SysFont("arial", scaled(20), bold=True),
        "big" : pygame.font.SysFont("arial", scaled(46), bold=True),
        "start_title" : pygame.font.SysFont("arial", scaled(26), bold=True),
        "end_title" : pygame.font.SysFont("arial",scaled(34), bold=True),
        "message" : pygame.font.SysFont("arial", scaled(22)),
        "hint" : pygame.font.SysFont("arial", scaled(16), italic=True),       
        
    }
    

    
    
    a_preset = [0.3, 1, 2, 4, 5, 9, 21]
    
    

    game_mode_list = ["freeflight", "ladder", "lead"]
    mode_cycler = cycle(game_mode_list)
    

    game = {
        "theta" : 0.05,
        "omega" : 0,
        "a" : a_preset[0],
        "lag_ms" : 0,
        "gust" : 0,
        "command" : 0, # overcoming the flickering of the stick not following the how quickly it may move, cuz a stick cannot teleport from -1 to 1 instantly - i need to add
        "I" : 0,
        "target":0,
        "game_state" : "start",
        "flight_time" : 0,
        "game_time" : 0,
        "just_finished":False,
        "lead_angle":0,
        "time_on_target" : 0,
        "on_target" : False,      
        "stick" : 0,
        "last_stick" : 0,
        "u" : 0,
        "queue" : [],
        "a_counter" : 0,
        "pilot_mode" : "unassisted",
        "game_mode" : next(mode_cycler),
        "parameters_locked" : True,
        "gust_generator_random" : random.Random(20.06),
        "fps" : 0,
        "last_far_x_pos" : None,
        "attempt_count" : 0,
        "aim_error_sum" : 0,
        "stick_reversals" : 0,
        "last_stick_direction" : 0,
        "crashes" : 0
        
    }

    
    
    phases = calculate_phases(20.06)
    
    #-------------------------------------------------------------------------------

    

    
    
    
        
    

    if not IN_BROWSER:
        while True:
            print(f"Press ENTER for new player: P{get_latest_player_number() + 1}")
            player_name = input("Continue another player = type code(eg. P14): ").strip()

            if player_name == "":
                player_name = f"P{get_latest_player_number() + 1}"
                break

            if player_name == "-":
                break

            if player_name[0].upper() == "P" and player_name[1:].isdigit() and int(player_name[1:]) >= 1 and int(player_name[1:]) <= get_latest_player_number():
                player_name = f"P{int(player_name[1:])}"
                break
            print()
            print("Please enter a valid name.")
        fetch_last_attempt(game, player_name)
    else:
        player_name = "web_guest"
    print()
    print(f"Current player: {player_name}")

    game["research_mode"] = player_name[0] == "P"
    if game["research_mode"]:
        runs = EVEN_PLAYER_RUNS if int(player_name[1:]) % 2 == 0 else ODD_PLAYER_RUNS
        load_study_run(game, runs)

    
    
    
        
    
    running = True
    while running:
        
        if IN_BROWSER:
            ms = clock.tick() # no limit, browser sets the pace
        else:
            ms = clock.tick(60) # Amount of FRAMES per SECOND so: ONE frame after every 1/60 = 0.01666667s or as it calculates 1s = 1000ms so it outputs 1000/60 = 16.666667 miliseconds per frame MAX, or less, if PC is slow        
        game["fps"] = clock.get_fps()

        # We do not put the frame rate to be 240 because updating the screen 
        # that many times would be demanding and its easier to do 4 physics calculations and 
        # show the plane after that finished moment
        # If it had been 240, in case of a slow pc it would make the game run in slow motion bc the screen couldnt catch up
        # so refresh 60 fps and draw at 240 fps makes pc's be able to draw it easily while showing the close to true movement
        # since smaller the DT the more accurate to real flight


        
        
        #---------------------------------------------------------input:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            
            if event.type == pygame.KEYDOWN: # Flight modes - unaided flight, fly-by-wire assisted(with a few variants) and pure computer fly-by-wire 
                if event.key == pygame.K_l and event.mod & pygame.KMOD_CTRL and event.mod & pygame.KMOD_SHIFT:
                    game["parameters_locked"] = True
                elif event.key == pygame.K_u and event.mod & pygame.KMOD_CTRL and event.mod & pygame.KMOD_SHIFT:
                    game["parameters_locked"] = False

                if event.key == pygame.K_BACKSPACE and game["research_mode"]:
                    if game["game_state"] != "flying" and game["attempt_count"] > 0:
                        game["attempt_count"] -= 1
                    load_study_run(game, runs)
                
                if not game["parameters_locked"]:
                    if event.key == pygame.K_UP:   
                        if game["game_mode"] != "ladder":                     
                            game["a_counter"] += 1
                            if game["a_counter"] > len(a_preset)-1:
                                game["a_counter"] -= 1
                            game["a"] = a_preset[game["a_counter"]]                       
                        
                    elif event.key == pygame.K_DOWN:
                        if game["game_mode"] != "ladder":
                            game["a_counter"] -= 1
                            if game["a_counter"] < 0:
                                game["a_counter"] += 1
                            game["a"] = a_preset[game["a_counter"]]
                    
                    elif event.key == pygame.K_RIGHT:                        
                        increase_lag(game)                                             
                    elif event.key == pygame.K_LEFT:                        
                        decrease_lag(game)
                    if game["game_state"] == "start":
                        if event.key == pygame.K_m:   
                            game["game_mode"] = next(mode_cycler)
                            game["game_state"] = "start"
                            game["a"] = a_preset[game["a_counter"]]
                    if game["game_state"] == "start" or game["game_state"] == "flying":
                        if event.key in KEY_PRESSED_TO_PILOT_MODE:
                            game["pilot_mode"] = KEY_PRESSED_TO_PILOT_MODE[event.key] 
                            game["I"] = 0
                            if game["game_mode"] == "ladder" or game["game_mode"] == "lead":
                                game["game_state"] = "start"
                                reset_run(game)
                            elif game["game_mode"] == "freeflight":
                                game["command"] = game["theta"]
                        elif event.key == pygame.K_r:
                            game["game_state"] = "start"
                            game["a"] = a_preset[game["a_counter"]]
                            reset_run(game)
                            
                    
                        
                        

                if game["game_state"] == "start" or game["game_state"] == "finished":
                    if event.key == pygame.K_SPACE:
                        if game["game_state"] == "finished":
                            game["game_state"] = "start"
                            if game["research_mode"]:
                                load_study_run(game, runs)

                        else:
                            game["game_state"] = "flying"
                            pygame.mouse.set_pos((round(SCREEN_WIDTH * 0.75), SCREEN_HEIGHT // 2))
                        reset_run(game)
                        
                        
                            
                        

                        
                
                        

                    
        
        

        if game["game_state"] == "flying":           
            game["stick"] = read_stick(pygame.mouse.get_pos()[1])


        #------------------------------------------------update:

        
        if game["game_state"] == "flying":
            game["I"] = game["I"] + (game["target"]-game["theta"])*DT
            game["command"] = get_stick_command(game["command"], make_target(game["stick"], game["a"]))  # real fly by wire computers refresh between 40 and 80 times a second
            game["target"] = game["command"]
            game["u"] = pilot_push(game["pilot_mode"], game["target"], game["theta"], game["omega"], game["a"], game["game_mode"], game["I"], game["stick"], game["lead_angle"])
            
                
                
            
                

        
        # Capped at 24 so a frozen screen doesnt simulate many second of flight in 1 single frame
        # which happens because ms becomes huge
        # and only computers running below 10fps wont show real time physics (and below 10 fps the game is unplayable anyway)
        steps_per_frame = max(1, min(round(ms / 1000 / DT), 24))  # (1/DT)/(1000/ms) At the desired frame rate, it mathces the 4 frames needed (240 / 60 = 4)  and at lower frame rates it increases the amount of repetitions ensuring that the game runs at the same rate even if the pc is slow (for example fps = 30 then the repetitions are 240 / 30 = 8, so it catches up and it moves as usual, just a little more jumpy and laggy). 
        for step in range(steps_per_frame):
            game["game_time"] += DT
            if game["game_state"] == "flying":  
                game["flight_time"] += DT              
                game["queue"].append(game["u"])
                u_used = game["queue"].pop(0)
                game["gust"] = 0.992 * game["gust"] + game["gust_generator_random"].gauss(0, 0.05) # 0.992 chosen so it fades to HALF of the gust in about ln(0.5)/ln(0.992) = 86.30 steps which is about 86.3 * DT = 0.359 seconds. And random values will mostly be between 0.1 and -0.1 cuz of standard deviation being 0.05 cuz 95 rule is 2*0.05 = 0.1.. 0.4 s.d. and 0.1 to -0.1 is per kick fix comment          
                          
                
                game["theta"], game["omega"] = physics_step(game["theta"], game["omega"], game["a"], game["gust"], u_used)
                
                if game["game_mode"] == "lead" or game["game_mode"] == "ladder":

                    change = game["stick"] - game["last_stick"]
                    if abs(change) > 0.01: # ignoring mouse jitter
                        direction = 1 if change > 0 else -1
                        if game["last_stick_direction"] != direction and game["last_stick_direction"] != 0:
                            game["stick_reversals"] += 1
                        game["last_stick_direction"] = direction

                    game["stick_travel_total"] += abs(change)
                    game["last_stick"] = game["stick"]

                    


                if game["game_mode"] == "lead":
                    game["lead_angle"] = calculate_lead_angle(phases, game["flight_time"], game["a"])
                    game["aim_error_sum"] += abs(game["theta"]-game["lead_angle"]) * DT
                    
                    if abs(game["theta"]-game["lead_angle"]) < TARGET_ALIGNMENT_TOLERANCE:
                        game["time_on_target"] = game["time_on_target"] + DT
                        game["on_target"] = True
                    else:
                        game["on_target"] = False
                    if game["flight_time"] >= 30:
                        game["game_state"] = "finished"
                        game["just_finished"] = True

                elif game["game_mode"] == "ladder":                                
                    game["a"] = LADDER_START_A + game["flight_time"]/15
                    if game["a"] > 40:
                        game["game_state"] = "finished"
                        game["just_finished"] = True
                


            elif game["game_state"] == "start": # initial game screen
                
                game["gust"] = 0.992 * game["gust"] + random.gauss(0, 0.08) # a little higher than acutal flight so its not stationary on the start screen              
                u_used = pilot_push("autopilot", 0, game["theta"], game["omega"], game["a"], "freeflight")       
                game["theta"], game["omega"] = physics_step(game["theta"], game["omega"], game["a"], game["gust"], u_used) 
            
            if abs(game["theta"]) > CRASH_ANGLE and game["game_state"] == "flying": # Resets the plane when it is clear it will crash
                
                if game["game_mode"] == "lead": # since there was a limitiation in my study that people crashing quickly yield very little data I made it so that it just resets and stops only at the end of the 30 seconds
                    game["crashes"] += 1
                    game["theta"] = 0.05
                    game["omega"] = 0
                    game["command"] = 0
                    game["u"] = 0
                    game["stick"] = 0
                    game["last_stick"] = 0
                    game["queue"] = [0] * get_queue_length(game["lag_ms"])
                    pygame.mouse.set_pos((round(SCREEN_WIDTH * 0.75), SCREEN_HEIGHT // 2))
                else:
                    game["game_state"] = "finished"
                    game["just_finished"] = True

                
                
                

        
                

        #-----------------------------------------------------------------draw:
        draw_everything(screen, game, images, fonts)
        
        
        
        #------------save run:
        save_run_if_finished(game, player_name)
        

        await asyncio.sleep(0) # browser controls frame rate so it comes back when the screen is ready for the next frame
    pygame.quit()



if __name__ == "__main__":
    asyncio.run(main())