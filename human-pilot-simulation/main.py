import math
import os
import asyncio
import random
import sys
import csv

from itertools import cycle # for the mode iterations
import pygame

#--------------------------------------------------------------------

SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 675


#Where the jet's center of mass sits in the image, as a fraction of the
#image's width and height, measured from the top-left corner. Those numbers
#are estimated from the image

CENTER_OF_MASS_RATIO_X = 0.47
CENTER_OF_MASS_RATIO_Y = 0.77

CRASH_ANGLE = 1.05

MAX_STICK_TRAVEL_PX = SCREEN_HEIGHT * 0.4 # How far the mouse moves from center to its -1 or +1 position of the stick
LEAD_JET_DISTANCE = 0.67 * SCREEN_HEIGHT

TARGET_ALIGNMENT_TOLERANCE = math.radians(5) #degrees

DT = 1/240 # 1 / ((60 frames per second) * (4 repetitions per frame cuz otherwise its too slow)) -> frame and frame cancel and 1/s becomes s so 1/240s   TIME PER ONE OF THE 4 STEPS
U = 3 
IN_BROWSER = sys.platform == "emscripten"

LAYER_SPEEDS = {} # add layer speeds for the parallax


current_folder = os.path.dirname(os.path.abspath(__file__))

#-----------------------------------


def read_stick(mouse_y):        
    stick = (SCREEN_HEIGHT/2 - mouse_y)/(MAX_STICK_TRAVEL_PX) # distance from the center divided by a certain percentage of the screen, so when it exceedes it we can cap it at 1
    stick = max(-1, min(stick, 1))
    return stick
def draw_stick_bar(screen, stick):
    capped_stick_bar = SCREEN_HEIGHT//2-stick*(MAX_STICK_TRAVEL_PX) # derived formula from the for 'stick', taking in the capped values of the stick to cap those controls, since the rectangles need the TOP/BOTTTOM position of the rectangle 
    #pygame.draw.rect(screen, "white", (50,SCREEN_HEIGHT//2-(SCREEN_HEIGHT*0.4),34,SCREEN_HEIGHT*0.5 - (SCREEN_HEIGHT//2-(SCREEN_HEIGHT*0.4))))
    #pygame.draw.rect(screen, "white", (50,SCREEN_HEIGHT*0.5,34,-(SCREEN_HEIGHT*0.5-(SCREEN_HEIGHT//2+(SCREEN_HEIGHT*0.4)))))

    # CLEAN UP THIS PART KASNIJE

    pygame.draw.rect(screen, "white", (50,SCREEN_HEIGHT//2-(MAX_STICK_TRAVEL_PX),34,-2*(SCREEN_HEIGHT*0.5-(SCREEN_HEIGHT//2+(MAX_STICK_TRAVEL_PX)))))
    if stick > 0: # Draw rectangles that are used for visualising the pilots push         
        pygame.draw.rect(screen, "saddlebrown", (50,capped_stick_bar,34,SCREEN_HEIGHT*0.5 - capped_stick_bar))
    else:        
        pygame.draw.rect(screen, "saddlebrown", (50,SCREEN_HEIGHT*0.5,34,-(SCREEN_HEIGHT*0.5-capped_stick_bar)))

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

def mouse_y(mouse_pos):
    return pygame.mouse.get_pos()[1]

def mouse_x(mouse_pos):
    return pygame.mouse.get_pos()[0]

def pilot_push(pilot_mode, target, theta, omega, a, game_mode, I=0, stick=0, lead_angle=0):
    if pilot_mode == "user":                       
        u = 3*stick
        
    elif pilot_mode == "fbw_pid":        
        u = 10*(target - theta) - 3*omega + 2 * I   # Implementing classical PID. Regular PD does NOT work since the plane stabilises at the wrong position because of the additional push of the a*theta. alpha = 2 * 0.3 + 10 * (0.3 - 0.3) = 0.6 while alpha = 2 * 0.375 + 10(0.3 - 0.375) = 0 so we need I to measure the addition of previous errors
    elif pilot_mode == "fbw_pd_hold":
        u = 10*(target - theta) - 3*omega - a * theta # mistake in previous versions fixed whopsiess
    elif pilot_mode == "fbw_pd_best": # there is no PID since the times to stabilise have proven this not to work, since it pushes AGAINST the element -a*target(which is there to be a counterpush to the a), making the plane move a more unstable angle.. might add it just as a demonstration
        u = -a*theta + (a+6)*(target-theta) - (a/3+5)*omega   # add the derivation of the (2*a+6) and (a/3+5) and the hell of the math needed for that. maybe in readme? or just upload the whole maturski i samo kazem na kojim je stranicama? idk
        # expressing it as -a*theta + (a+6)*(target-theta) - (a/3+5)*omega make it more intuitive to notice the pushback/hold and extra elemet..
        # (2*a+6)*(target - theta) - (a/3+5)*omega - a * target   ->   Kp*(target - theta) - Kd * omega    -> when putting an equivalent to this part I made in Colab
    elif pilot_mode == "comp":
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

def new_run(lag_ms):
    # theta, omega, gust, I, queue, command, flight_time, lead_angle, time_on_target
    return 0.05, 0, 0, 0, [0]*get_queue_length(lag_ms), 0, 0, 0, 0 # SECONDS / DT => seconds to number of steps  ->    200 / 1000 / time per one of the 4 steps = 48 meaning 200ms is equivalent of 48 steps in our game

def get_image(image_file_name):
    # Load the jet image from the same folder as the script so its accessed no matter from which place the python runs from
    #current_folder = os.path.dirname(__file__)
    image_path = os.path.join(current_folder, image_file_name)
    image = pygame.image.load(image_path).convert_alpha()
    return image

def draw_text(text, font, text_col, x_center, y_center, screen):
    img = font.render(text, True, text_col) #convert it into an image, images are surfaces, they are like unsticked stickers so they cant be assinged a position, and rect's are like borders you place before placing that sticker
    rect = img.get_rect(center=(x_center,y_center)) # set the center to be our deisred values. The values for rect.x and rect.y shift with it, so they are the top-left position values with our desired center, so its all good 
    screen.blit(img, (rect.x,rect.y)) # position the image, using the top-left point with our center placed correctly
def draw_transparent_rect(x_center, y_center, width, height, color_with_transparency, screen):
    rectangle_surface = pygame.Surface((width, height), pygame.SRCALPHA) # ensure it can be transparent with SRCALPHA 
    rectangle_surface.fill(color_with_transparency)

    rect = rectangle_surface.get_rect(center=(x_center,y_center)) # center the rect position
    screen.blit(rectangle_surface, (rect.x,rect.y))

def add_run_to_csv(player_name, game_mode, pilot_mode, lag, a, score, CH_rating="-"): # Adding this so I can create a mini research
    if IN_BROWSER:
        return
    else:
        csv_path = os.path.join(current_folder, "player_runs.csv")
        row = [player_name, game_mode, pilot_mode, lag, a, score, CH_rating] # Cooper–Harper rating scale, scale for rating the difficulty or handling an aircraft - only after the lead jet mode
        file_is_empty = (not os.path.exists(csv_path)) or (os.path.getsize(csv_path) == 0) # either it stops at it not existing or if it exists checks if empty
        with open(csv_path, "a", newline="") as csv_file:        
            writer = csv.writer(csv_file)        
            if file_is_empty:
                writer.writerow(["Player name", "Game mode", "Pilot mode", "Lag (ms)", "Instability coefficient(a)", "Score", "CH_rating"])
            writer.writerow(row)

def draw_start_screen(screen, game_mode):
    rectangle_width = 520
    rectangle_height = 170
    draw_transparent_rect(SCREEN_WIDTH//2, SCREEN_HEIGHT//4, rectangle_width, rectangle_height, (0,0,0,150), screen)
    title_font = pygame.font.SysFont("Arial", 30)
    small_font = pygame.font.SysFont("Arial", 20)
    draw_text("Fly-by-wire fighter jet stabilisation", title_font, (255,255,255), SCREEN_WIDTH//2, SCREEN_HEIGHT//4-rectangle_height//4, screen)
    draw_text("Press SPACE to begin", title_font, (255,255,255), SCREEN_WIDTH//2, SCREEN_HEIGHT//4, screen)
    draw_text(f"Current game mode: {game_mode}", small_font, (255,255,255), SCREEN_WIDTH//2, SCREEN_HEIGHT//4+rectangle_height//4+rectangle_height//8, screen)

def draw_flight_info(screen, flight_time, game_mode, pilot_mode, a, lag_ms, on_target, time_on_target, fonts):
    font1, font2, font3 = fonts["small"], fonts["big"], fonts["medium"]
    
    if game_mode == "freeflight":    
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  a = {a:.1f}  |  {lag_ms} ms lag", font1, (0,0,0), SCREEN_WIDTH//2+2, 25, screen) #shadow
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  a = {a:.1f}  |  {lag_ms} ms lag", font1, (255,255,255), SCREEN_WIDTH//2, 23, screen) 
        draw_text(f"{flight_time:.1f} s", font2, (0,0,0), SCREEN_WIDTH//2+2, 62, screen) # shadow
        draw_text(f"{flight_time:.1f} s", font2, (255,255,255), SCREEN_WIDTH//2, 60, screen)
    elif game_mode == "ladder":
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  {lag_ms} ms lag", font1, (0,0,0), SCREEN_WIDTH//2+2, 25, screen) #shadow
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  {lag_ms} ms lag", font1, (255,255,255), SCREEN_WIDTH//2, 23, screen) 
        draw_text(f"a = {a:.1f}", font2, (0,0,0), SCREEN_WIDTH//2+2, 62, screen) # shadow
        draw_text(f"a = {a:.1f}", font2, (255,255,255), SCREEN_WIDTH//2, 60, screen)
        draw_text(f"time: {flight_time:.1f} s", font3, (0,0,0), SCREEN_WIDTH//2+2, 106, screen) # shadow
        draw_text(f"time: {flight_time:.1f} s", font3, (255,230,240), SCREEN_WIDTH//2, 104, screen)
    elif game_mode == "lead":
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  a = {a:.1f}  |  {lag_ms} ms lag", font1, (0,0,0), SCREEN_WIDTH//2+2, 25, screen) #shadow
        draw_text(f"Game mode: {game_mode}  |  Pilot mode: {pilot_mode}  |  a = {a:.1f}  |  {lag_ms} ms lag", font1, (255,255,255), SCREEN_WIDTH//2, 23, screen) 
        draw_text(f"{(abs(30-flight_time)):.1f} s", font2, (0,0,0), SCREEN_WIDTH//2+2, 62, screen) # shadow
        draw_text(f"{(abs(30-flight_time)):.1f} s", font2, (255,255,255), SCREEN_WIDTH//2, 60, screen)
        if on_target:
            draw_text(f"on target: {round(100*time_on_target/flight_time)}%", font3, (0,0,0), SCREEN_WIDTH//2+2, 106, screen) # shadow
            draw_text(f"on target: {round(100*time_on_target/flight_time)}%", font3, (255,205,90), SCREEN_WIDTH//2, 104, screen)
        else:
            draw_text(f"on target: {round(100*time_on_target/flight_time)}%", font3, (0,0,0), SCREEN_WIDTH//2+2, 106, screen) # shadow
            draw_text(f"on target: {round(100*time_on_target/flight_time)}%", font3, (255,230,240), SCREEN_WIDTH//2, 104, screen)



    

def draw_crashed_screen(screen):
    draw_transparent_rect(SCREEN_WIDTH//2, SCREEN_HEIGHT//4, 520, 170, (255,0,0,150), screen)
    text_font = pygame.font.SysFont("Arial", 20)
    draw_text("LOST CONTROL, press SPACE to restart", text_font, (255,255,255), SCREEN_WIDTH//2, SCREEN_HEIGHT//4-170//4, screen)
def write_out_difficulty_details():
    print()
    print("1-3: Easy, no pilot compensation needed for desired aircraft performance")
    print("4-6: Annoying but doable, minor to moderate pilot compensation needed")
    print("7-9: Hard, considerable pilot compensation needed")
    print("10: Impossible, desired performance not achiavable")
    print()
           
def draw_a_jet(screen, original_jet_image, angle, position_from_center_x, position_from_center_y, scale, game_time=0):
    #Complications I stumbled upon: I cannot keep track of the center of mass since 
    #the image's rectangle constantly changes dimensions and they dont stay constant
    #so I had to figure out that the center of the image always has the same position
    #and that the vector from center of mass to the center of the image is ALWAYS
    #constant since its a pivot

    # Experimenting with making the plane turn around its center of mass. Complicated for some reason. 
    # Process goes like: look at original image, rotate it x degrres, position it exactly on its center 
    # of mass and copy it onto the screen. The screen fill covers the whole canvas over so many pictures
    # dont pile up on top of each other        
       
    final_jet_image = pygame.transform.scale_by(original_jet_image, scale)
    final_jet_width = final_jet_image.get_width()
    final_jet_height = final_jet_image.get_height()

    center_of_mass_offset_x = CENTER_OF_MASS_RATIO_X * final_jet_width
    center_of_mass_offset_y = CENTER_OF_MASS_RATIO_Y * final_jet_height

    center_of_mass_to_image_center_x = 0.5 * final_jet_width - center_of_mass_offset_x
    center_of_mass_to_image_center_y = 0.5 * final_jet_height - center_of_mass_offset_y

    rotated_jet_image = pygame.transform.rotate(final_jet_image, math.degrees(angle)) # rotate the original image by the angle and store that image as the current one, turn into degrees from radians since thats what this function uses. images are in the form of surfaces
    rotated_jet_rect = rotated_jet_image.get_rect()
    rotated_jet_rect.x = SCREEN_WIDTH // 2 - rotated_jet_rect.width // 2 + center_of_mass_to_image_center_x * math.cos(angle) + center_of_mass_to_image_center_y * math.sin(angle) + position_from_center_x
    rotated_jet_rect.y = SCREEN_HEIGHT // 2 - rotated_jet_rect.height // 2 + center_of_mass_to_image_center_y * math.cos(angle) - center_of_mass_to_image_center_x * math.sin(angle) - position_from_center_y + round(6 * math.sin((game_time/4.8)*2*3.14)) # I almost up on this part cuz it didnt work.. you gotta split the main vector from the center of image to center of mass(that vector's magitude stays constant as it rotates since it goes from the center of the image itself to some point on the image) into two vectors but those two vectros also gain their own two vectors since they turn too and the x vector now has y component and y vector has x component and thats why we have two sin and cos per vector.. AI helped me with this minus and nudged me a little 
    screen.blit(rotated_jet_image, (rotated_jet_rect.x, rotated_jet_rect.y))    # image is copied onto the surface and put on a position  

def draw_gunsight(screen, original_gunsight_image, angle, position_from_center_x, position_from_center_y, scale=1):
           
    final_gunsight_image = pygame.transform.scale_by(original_gunsight_image, scale)
    gunsight_rect = final_gunsight_image.get_rect()
    gunsight_rect.x = SCREEN_WIDTH // 2 + position_from_center_x - gunsight_rect.width // 2
    gunsight_rect.y = SCREEN_HEIGHT // 2 - position_from_center_y - gunsight_rect.height // 2
    screen.blit(final_gunsight_image, gunsight_rect)    # image is copied onto the surface and put on a position  


def draw_everything(screen, game, images, fonts):
    #screen.fill("skyblue")      
    draw_background(screen, images["background_layers"], game["game_time"])
    
    
    if game["game_mode"] == "lead":
        draw_a_jet(screen, images["lead_jet"], game["lead_angle"], LEAD_JET_DISTANCE*math.cos(game["lead_angle"]), LEAD_JET_DISTANCE*math.sin(game["lead_angle"]), 0.35)
        draw_gunsight(screen, images["current_gunsight"], game["theta"], LEAD_JET_DISTANCE*math.cos(game["theta"]), LEAD_JET_DISTANCE*math.sin(game["theta"]))
    # draw_transparent_rect(SCREEN_WIDTH//2, round(SCREEN_HEIGHT*(0.75)), SCREEN_WIDTH, SCREEN_HEIGHT*0.25, (137, 81, 41, 255), screen)       gotta add ground
    draw_a_jet(screen, images["jet"], game["theta"], 0, 0, 0.17, game["game_time"])
    if game["game_state"] == "flying":            
        draw_stick_bar(screen, game["stick"])
    elif game["game_state"] == "start":
        draw_start_screen(screen, game["game_mode"])            
    elif game["game_state"] == "crashed":
        draw_crashed_screen(screen) 
    draw_flight_info(screen, game["flight_time"], game["game_mode"], game["pilot_mode"], game["a"], game["lag_ms"], game["on_target"], game["time_on_target"], fonts)   


    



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
    return round(lag_ms / 1000 / DT)

def get_background_layers():
    background_layers = {}
    bg_folder = os.path.join(current_folder, "backgrounds") 
    for file_name in os.listdir(bg_folder):
        file_path = os.path.join(bg_folder, file_name)
        raw_layer = get_image(file_path)
        scaled_layer = pygame.transform.scale(raw_layer, (SCREEN_WIDTH, SCREEN_HEIGHT))
        background_layers[file_name] = scaled_layer
    return background_layers

def draw_background(screen, background_layers, game_time): # Suprisingly easy to implement paralax scrolling with some images made in layers.. AI helped me with those constants for speed
    for file_name, layer in background_layers.items():
        
        if file_name == "01_sky.png" or file_name == "02_sun.png":
            screen.blit(layer, (0,0))
        elif file_name == "03_clouds_high.png":
            screen.blit(layer, (-(7.5*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(7.5*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "04_mountains_far.png":
            screen.blit(layer, (-(18*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(18*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "05_clouds_mid.png":
            screen.blit(layer, (-(30*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(30*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "06_mountains_near.png":
            screen.blit(layer, (-(45*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(45*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "07a_hills_back.png":
            screen.blit(layer, (-(75*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(75*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "07b_hills_middle.png":
            screen.blit(layer, (-(108*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(108*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "07c_hills_front.png":
            screen.blit(layer, (-(150*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(150*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        elif file_name == "08_clouds_front.png":
            screen.blit(layer, (-(37.5*game_time)%SCREEN_WIDTH,0))
            screen.blit(layer, (-(37.5*game_time)%SCREEN_WIDTH - SCREEN_WIDTH,0))
        #screen.blit(layer, ((7.5*game_time)%SCREEN_WIDTH,0))
            #screen.blit(layer, (x - SCREEN_WIDTH,0))

def calculate_phases(seed):
    random_number_maker = random.Random(seed) # Ensures every random run is the same. basically just put this random.Random(seed) with literally any number and then just take a unirofmly random number random_number_maker.uniform(0,2*pi) and it always gives the same random numbers for every player run. its like seeds in minecraft xD
    return [random_number_maker.uniform(0,2*math.pi) for _ in range(8)]
def calculate_lead_angle(phases, flight_time, a):
    return 0.9*make_max_target(a)*(0.5668*math.sin(0.4189*flight_time + phases[0]) + 0.2519*math.sin(0.6283*flight_time + phases[1]) + 0.0907*math.sin(1.0472*flight_time + phases[2]) + 0.0463*math.sin(1.4661*flight_time + phases[3]) + 0.0187*math.sin(2.3038*flight_time + phases[4]) + 0.0134*math.sin(2.7227*flight_time + phases[5]) + 0.0078*math.sin(3.5605*flight_time + phases[6]) + 0.0043*math.sin(4.8171*flight_time + phases[7]) )



async def main():

    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH,SCREEN_HEIGHT))
    # This is just resizing it in web since it was over the whole screen and really hard to play:
    
    center_screen_in_web()   

    clock = pygame.time.Clock()


    #------------------------------------------    
    
    
    
    images = {
        "jet" : get_image("jet1.png"),
        "yellow_gunsight" : get_image("gunsight_yellow.png"),
        "red_gunsight" : get_image("gunsight_red.png"),
        "lead_jet" : get_image("jet2.png"),
        "background_layers" : get_background_layers(),
        "current_gunsight" : get_image("gunsight_yellow.png")
    }
    
    current_gunsight_image = images["yellow_gunsight"]
    
    
    #-----------------------------------------------------------------------------------
    fonts = {
        "small": pygame.font.SysFont("arial", 18, bold=True),
        "big" : pygame.font.SysFont("arial", 46, bold=True),
        "medium": pygame.font.SysFont("arial", 20, bold=True)
    }
    

    
    
    a_preset = [1, 2, 4, 9, 21]
    
    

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
        "just_crashed":False,
        "lead_angle":0,
        "time_on_target" : 0,
        "on_target" : False,      
        "stick" : 0,
        "u" : 0,
        "queue" : [],
        "a_counter" : 0,
        "pilot_mode" : "user",
        "game_mode" : next(mode_cycler)

    }
    
    phases = calculate_phases(20.06)
    
    #-------------------------------------------------------------------------------

    key_pressed_to_pilot_mode = {
        pygame.K_1:"user", 
        pygame.K_KP1:"user", 
        pygame.K_2:"fbw_pid", 
        pygame.K_KP2:"fbw_pid", 
        pygame.K_3:"fbw_pd_hold", 
        pygame.K_KP3:"fbw_pd_hold", 
        pygame.K_4:"fbw_pd_best", 
        pygame.K_KP4:"fbw_pd_best", 
        pygame.K_5:"comp", 
        pygame.K_KP5:"comp"}

    
    
    
        
    running = True
    player_name = "hamza"#input("Name:")

    while running:
        
        ms = clock.tick(60) # Amount of FRAMES per SECOND so: ONE frame after every 1/60 = 0.01666667s or as it calculates 1s = 1000ms so it outputs 1000/60 = 16.666667 miliseconds per frame MAX, or less, if PC is slow        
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
                
                if game["game_state"] == "flying":
                    if event.key in key_pressed_to_pilot_mode:
                        game["pilot_mode"] = key_pressed_to_pilot_mode[event.key] 
                        I = 0
                        if game["game_mode"] == "ladder" or game["game_mode"] == "lead": # should I do this the other way around
                            game["game_state"] = "start"
                        elif game["game_mode"] == "freeflight":
                            game["command"] = game["theta"]

                    elif event.key == pygame.K_UP:   
                        if game["game_mode"] != "ladder":                     
                            game["a_counter"] += 1
                            if game["a_counter"] > len(a_preset)-1:
                                game["a_counter"] -= 1
                            game["a"] = a_preset[game["a_counter"]]
                        
                        
                    elif event.key == pygame.K_DOWN:
                        game["a_counter"] -= 1
                        if game["a_counter"] < 0:
                            game["a_counter"] += 1
                        game["a"] = a_preset[game["a_counter"]]
                    elif event.key == pygame.K_m:   
                        game["game_mode"] = next(mode_cycler)
                        game["game_state"] = "start"
                        game["a"] = a_preset[game["a_counter"]]
                    elif event.key == pygame.K_r:
                        game["game_state"] = "start"
                        game["a"] = a_preset[game["a_counter"]]
                    elif event.key == pygame.K_RIGHT:                        
                        game["lag_ms"] += 50                        
                        game["queue"] = get_increased_queue(game["lag_ms"], game["queue"])                        
                    elif event.key == pygame.K_LEFT:                        
                        game["lag_ms"] = max(0, game["lag_ms"] - 50)                        
                        game["queue"] = get_decreased_queue(game["lag_ms"], game["queue"])
                        
                        

                elif game["game_state"] == "start" or game["game_state"] == "crashed":                        
                    if event.key == pygame.K_SPACE:
                        game["game_state"] = "flying"
                        game["theta"], game["omega"], game["gust"], game["I"], game["queue"], game["command"], game["flight_time"], game["lead_angle"], game["time_on_target"] = new_run(game["lag_ms"])
                        if game["game_mode"] == "ladder":
                            game["a"] = 1
                        
                            
                        

                        
                
                        

                    
        
        

        if game["game_state"] == "flying":           
            game["stick"] = read_stick(mouse_y(pygame.mouse.get_pos()))


        #------------------------------------------------update:

        
        if game["game_state"] == "flying":
            game["I"] = game["I"] + (game["target"]-game["theta"])*DT
            game["command"] = get_stick_command(game["command"], make_target(game["stick"], game["a"]))  # real fly by wire computers refresh between 40 and 80 times a second
            game["target"] = game["command"]
            game["u"] = pilot_push(game["pilot_mode"], game["target"], game["theta"], game["omega"], game["a"], game["game_mode"], game["I"], game["stick"], game["lead_angle"])
            
                
                
            
                



        steps_per_frame = max(1, round((1/DT)/(1000/ms)))  # At the desired frame rate, it mathces the 4 frames needed (240 / 60 = 4)  and at lower frame rates it increases the amount of repetitions ensuring that the game runs at the same rate even if the pc is slow (for example fps = 30 then the repetitions are 240 / 30 = 8, so it catches up and it moves as usual, just a little more jumpy and laggy)
        for step in range(steps_per_frame):
            game["game_time"] += DT
            if game["game_state"] == "flying":                
                game["queue"].append(game["u"])
                u_used = game["queue"].pop(0)
                game["gust"] = 0.992 * game["gust"] + random.gauss(0, 0.05) # 0.992 chosen so it fades to HALF of the gust in about ln(0.5)/ln(0.992) = 86.30 steps which is about 86.3 * DT = 0.359 seconds. And random values will mostly be between 0.1 and -0.1 cuz of standard deviation being 0.05 cuz 95 rule is 2*0.05 = 0.1              
                          
                
                game["theta"], game["omega"] = physics_step(game["theta"], game["omega"], game["a"], game["gust"], u_used)
                

                if game["game_mode"] == "lead":
                    #lead_gust = max(-1,min(1, 0.998845 * lead_gust + random.gauss(0, 0.024025))) # fading in about 2.5 seconds to half.. ADD FORMULA AND UNDERSTAND THIS, REMEMBER AS LEVEL STATISTICSSS
                    #lead_command = get_stick_command(lead_command, lead_gust * make_max_target(a), 0.2) # 240 * (x / 240) = 0.2 rad per second so x = 0.2..(240 cuz its INSIDE of the for loop) I want it much slower than 1 rad per second so 0.2 is a choice 
                    #lead_angle = lead_command
                    game["lead_angle"] = calculate_lead_angle(phases, game["flight_time"], game["a"])
                    
                    
                    if abs(game["theta"]-game["lead_angle"]) < TARGET_ALIGNMENT_TOLERANCE:
                        game["time_on_target"] = game["time_on_target"] + DT
                        images["current_gunsight"] = images["red_gunsight"]
                        game["on_target"] = True
                    else:
                        images["current_gunsight"] = images["yellow_gunsight"]
                        game["on_target"] = False
                    if game["flight_time"] >= 30:
                        game["game_state"] = "crashed"
                        game["just_crashed"] = True

                elif game["game_mode"] == "ladder":                                
                    game["a"] = 1 + game["flight_time"]/5
                    if game["a"] > 40:
                        game["game_state"] = "crashed"
                        game["just_crashed"] = True
                game["flight_time"] += DT


            elif game["game_state"] == "start": # initial game screen
                
                game["gust"] = 0.992 * game["gust"] + random.gauss(0, 0.08) # a little higher than acutal flight so its not stationary on the start screen              
                u_used = pilot_push("comp", 0, game["theta"], game["omega"], game["a"], "freeflight")       
                game["theta"], game["omega"] = physics_step(game["theta"], game["omega"], game["a"], game["gust"], u_used) 
            
            if abs(game["theta"]) > CRASH_ANGLE and game["game_state"] == "flying": # Resets the plane when it is clear it will crash
                game["game_state"] = "crashed"
                game["just_crashed"] = True
                
                
                

        if game["game_mode"] == "lead":
            if game["on_target"] == True:
                game["current_gunight"] = images["red_gunsight"]
            else:
                game["current_gunight"] = images["yellow_gunsight"]
                

        #-----------------------------------------------------------------draw:
        draw_everything(screen, game, images, fonts)
        
        pygame.display.flip()
        #draw_a_jet(screen, jet_image, lead_angle, LEAD_JET_DISTANCE*math.cos(lead_angle), LEAD_JET_DISTANCE*math.sin(lead_angle), 0.1) LEAD_JET_DISTANCE*math.cos(theta), LEAD_JET_DISTANCE*math.sin(theta)
        #---------------------------------------

        if game["just_crashed"]:
            game["just_crashed"] = False
            if game["game_mode"] == "ladder":
                score = game["a"]-1
                add_run_to_csv(player_name, game["game_mode"], game["pilot_mode"], game["lag_ms"], game["a"], score)
                
            elif game["game_mode"] == "lead":
                score = round(100 * (game["time_on_target"]/30)) # ajdust this
                if game["pilot_mode"] == "comp":
                    add_run_to_csv(player_name, game["game_mode"], game["pilot_mode"], game["lag_ms"], game["a"], score)
                else:
                    write_out_difficulty_details()
                    CH_rating = input("How difficult was the tracking: ")
                    add_run_to_csv(player_name, game["game_mode"], game["pilot_mode"], game["lag_ms"], game["a"], score, CH_rating)
                

        await asyncio.sleep(0) # line used for asyncio for some reason
    pygame.quit()



if __name__ == "__main__":
    asyncio.run(main())