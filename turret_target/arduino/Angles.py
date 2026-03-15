import math

class turret:

    def __init__(self, obj_x, obj_y, obj_z):
        self.obj_x = obj_x
        self.obj_y = obj_y
        self.obj_z = obj_z

    def offsets(self, offs_x=0, offs_y=0, offs_z=0):
        self.offs_x = offs_x
        self.offs_y = offs_y
        self.offs_z = offs_z

    def getAngles(self):

        z = self.obj_z - self.offs_z
        x = self.obj_x + self.offs_x
        y = self.obj_y + self.offs_y

        self.theta_x = math.degrees(math.atan(x/z)) + 90
        self.theta_y = 90 - math.degrees(math.atan(y/z))

        if self.theta_x < 0: self.theta_x = 0
        if self.theta_x > 180: self.theta_x = 180

        if self.theta_y < 0: self.theta_y = 0
        if self.theta_y > 180: self.theta_y = 180

    def getTheta_x(self):
        return self.theta_x

    def getTheta_y(self):
        return self.theta_y