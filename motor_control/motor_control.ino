// ================= PIN DEFINITIONS =================

// X motor direction pin
#define dirPinX 5

// X motor step pulse pin
#define stepPinX 2

// Y motor direction pin
#define dirPinY 6

// Y motor step pulse pin
#define stepPinY 3

// Driver enable pin
#define enablePin 8


// ================= MOTION PARAMETERS =================

// Delay between step pulses (speed control)
long stepDelay = 600;


// ================= FIELD PARAMETERS =================

// Total available travel in steps (each direction)
long fieldStepsX = 750;
long fieldStepsY = 750;

// ================= POSITION VARIABLES =================

// Current physical motor position (steps from home)
long posX = 0;
long posY = 0;


// ================= LOW LEVEL STEP FUNCTION =================

void stepMotor(int stepPin,int dirPin,bool dir,long steps,char axis)
{
  // Set motor direction
  digitalWrite(dirPin,dir);

  for(long i=0;i<steps;i++)
  {
    // Generate step pulse
    digitalWrite(stepPin,HIGH);
    delayMicroseconds(stepDelay);

    digitalWrite(stepPin,LOW);
    delayMicroseconds(stepDelay);

    // Update position tracking
    if(axis=='X')
    {
      if(dir) posX++;
      else posX--;
    }

    if(axis=='Y')
    {
      if(dir) posY++;
      else posY--;
    }
  }
}


// ================= MOVE TO ABSOLUTE POSITION =================

void moveTo(long x,long y)
{
  int enPin_state = digitalRead(enablePin);
  if(enPin_state == HIGH)
  {
    digitalWrite(enablePin, LOW);
    delay(100);
  }

  if(abs(x) > fieldStepsX || abs(y) > fieldStepsY)
  {
    Serial.println("POSITION OUT OF BOUNDS");
    return;
  }

  
  // Calculate movement distance
  long dx = x-posX;
  long dy = y-posY;

  // Determine direction
  bool dirX = dx>0;
  bool dirY = dy>0;

  // Absolute distance
  dx = abs(dx);
  dy = abs(dy);

  // Move X axis
  stepMotor(stepPinX,dirPinX,dirX,dx,'X');

  // Move Y axis
  stepMotor(stepPinY,dirPinY,dirY,dy,'Y');


  if(enPin_state == HIGH)
  {
    digitalWrite(enablePin, HIGH);
  }
}


// ================= SETUP =================

void setup()
{
  Serial.begin(115200);

  pinMode(enablePin,OUTPUT);
  digitalWrite(enablePin,LOW);

  pinMode(stepPinX,OUTPUT);
  pinMode(dirPinX,OUTPUT);

  pinMode(stepPinY,OUTPUT);
  pinMode(dirPinY,OUTPUT);

  Serial.println("READY");

  Serial.println("Commands:");

  Serial.println("GO x y  → move to absolute position");

  Serial.println("POS      → print position");

  Serial.println("HOME      → set current as home");

  Serial.println("EP 0/1   → set enable pin state");

  Serial.println("FS x y   → set field steps limits");

  Serial.println("SD n     → set step delay (microseconds)");
}


// ================= MAIN LOOP =================

void loop()
{
  if(Serial.available())
  {
    String cmd=Serial.readStringUntil('\n');

    cmd.trim();
    cmd.toUpperCase();


    // ABSOLUTE MOVE COMMAND
    if(cmd.startsWith("GO"))
    {
      int gx,gy;

      sscanf(cmd.c_str(),"GO %d %d",&gx,&gy);

      moveTo(gx,gy);

      Serial.println("GONE TO " + String(gx) + " " + String(gy));
      Serial.println("DONE");
    }



    // PRINT POSITION
    if(cmd=="POS")
    {
      Serial.print("POS ");

      Serial.print(posX);

      Serial.print(" ");

      Serial.println(posY);
    }


    // SET CURRENT POSITION AS HOME
    if(cmd=="HOME")
    {
      posX=0;
      posY=0;

      Serial.println("HOME SET");
    }


    // SET ENABLE PIN STATE
    if(cmd.startsWith("EP"))
    {
      int enPin_set;

      sscanf(cmd.c_str(),"EP %d",&enPin_set);
      
      // IF EP = 0 - LOW, EP = 1 - HIGH
      if (enPin_set == 0) {
        digitalWrite(enablePin, LOW);
        Serial.println("ENABLE LOW");
      } else if (enPin_set == 1) {
        digitalWrite(enablePin, HIGH);
        Serial.println("ENABLE HIGH");
      } else {
        Serial.println("INVALID EP VALUE");
      }
    }

    // SET FIELD STEP LIMITS
    if(cmd.startsWith("FS"))
    {
      long fsX, fsY;
      int parsed = sscanf(cmd.c_str(),"FS %ld %ld",&fsX,&fsY);

      if(parsed == 2 && fsX > 0 && fsY > 0)
      {
        fieldStepsX = fsX;
        fieldStepsY = fsY;
        Serial.println("FIELD " + String(fieldStepsX) + " " + String(fieldStepsY));
      }
      else
      {
        Serial.println("INVALID FS VALUE");
      }
    }

    // SET STEP DELAY
    if(cmd.startsWith("SD"))
    {
      long sd;
      int parsed = sscanf(cmd.c_str(),"SD %ld",&sd);

      if(parsed == 1 && sd > 0)
      {
        stepDelay = sd;
        Serial.println("STEP DELAY " + String(stepDelay));
      }
      else
      {
        Serial.println("INVALID SD VALUE");
      }
    }
  }
}
