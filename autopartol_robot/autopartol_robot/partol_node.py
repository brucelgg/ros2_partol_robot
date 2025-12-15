from geometry_msgs.msg import PoseStamped,Pose
from nav2_simple_commander.robot_navigator import BasicNavigator,TaskResult
import rclpy
import rclpy.time
from rclpy.node import Node
from tf2_ros import TransformListener, Buffer
from tf_transformations import euler_from_quaternion,quaternion_from_euler
import math
from autopartol_interfaces.srv import SpeechText
from sensor_msgs.msg import Image
import cv2
from cv_bridge import CvBridge

class PartolNode(BasicNavigator):
    def __init__(self, node_name='partol_node'):
        super().__init__(node_name)
        #declare param
        self.declare_parameter('initial_point',[0.0, 0.0, 0.0])
        self.declare_parameter('target_points',[0.0, 0.0, 0.0, 1.0, 1.0, 1.57])
        self.declare_parameter('img_save_path','')
        self.initial_point_ =self.get_parameter('initial_point').value
        self.target_points_ =self.get_parameter('target_points').value
        self.img_save_path_ =self.get_parameter('img_save_path').value

        self.buffer_ = Buffer()
        self.listener_ = TransformListener(self.buffer_, self)
        self.speech_client_ =self.create_client(SpeechText,'speech_text')
        #self.timer_ = self.create_timer(1, self.get_transform)
        self.cv_bridge_ = CvBridge()
        self.lastst_img_ = None
        self.img_sub_ =self.create_subscription(Image,'/camera_sensor/image_raw',self.img_callback,1)
    
    def img_callback(self,msg):
        self.lastst_img_ =msg
    
    def record_img(self):
        if self.lastst_img_ is not None:
            pose =self.get_current_pose()
            cv_image =self.cv_bridge_.imgmsg_to_cv2(self.lastst_img_)
            cv_image_fixed = cv2.cvtColor(cv_image, cv2.COLOR_RGB2BGR)
            cv2.imwrite(
                f'{self.img_save_path_}img_{pose.translation.x:3.2f}_{pose.translation.y:3.2f}.png',cv_image_fixed
            )

    def get_pose_by_xyyaw(self,x,y,yaw):
        pose = PoseStamped()
        pose.header.frame_id ='map'
        # return PoseStamped
        pose.pose.position.x = x
        pose.pose.position.y = y
        quat = quaternion_from_euler(0,0,yaw)
        pose.pose.orientation.x = quat[0]
        pose.pose.orientation.y = quat[1]
        pose.pose.orientation.z = quat[2]
        pose.pose.orientation.w = quat[3]
        return pose


    def init_robot_pose(self):
        self.initial_point_ =self.get_parameter('initial_point').value
        init_pose =self.get_pose_by_xyyaw(self.initial_point_[0],self.initial_point_[1],self.initial_point_[2])
        self.setInitialPose(init_pose)
        self.waitUntilNav2Active()


    def get_target_points(self):
        points=[]
        self.target_points_ =self.get_parameter('target_points').value
        for index in range(int(len(self.target_points_)/3)):
            x =self.target_points_[index*3]
            y =self.target_points_[index*3+1]
            yaw =self.target_points_[index*3+2]
            points.append([x,y,yaw])
            self.get_logger().info(f'get target point{index}->{x},{y},{yaw}')
        return points    
    
        

    


    def nav_to_pose(self,target_point):
        self.goToPose(target_point)
        while not self.isTaskComplete():
            feedback =self.getFeedback()
            self.get_logger().info(f'diatance rmaining: {feedback.distance_remaining}')
        result =self.getResult()
        self.get_logger().info(f'result: {result}')
    
    def get_current_pose(self):
        while rclpy.ok():
            try:
                result = self.buffer_.lookup_transform("map", "base_footprint", rclpy.time.Time(seconds=0), rclpy.time.Duration(seconds=1))
                transform = result.transform
                rotation_euler = euler_from_quaternion([
                    transform.rotation.x,
                    transform.rotation.y,
                    transform.rotation.z,
                    transform.rotation.w
                ])
                self.get_logger().info(f"平移:{transform.translation},旋转四元数:{transform.rotation}:旋转欧拉角:{rotation_euler}")
                return transform
            except Exception as e:
                self.get_logger().warn(f"不能够获取坐标变换，原因: {str(e)}")
                return None

    def speech_text(self,text):
        while not self.speech_client_.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('wait for speech service, waiting ......')
        request = SpeechText.Request()
        request.text = text
        future =self.speech_client_.call_async(request)
        rclpy.spin_until_future_complete(self,future)
        if future.result() is not None:
            response =future.result()
            if response.result ==True:
                self.get_logger().info(f'speech success: {text}')
            else:
                self.get_logger().warn(f'speech fail: {text}')
        else:
            self.get_logger().warn(f'requset service fail')




def main():
    rclpy.init()
    partol =PartolNode()
    partol.speech_text('wait init pose')
    # rclpy.spin(partol)
    partol.init_robot_pose()
    partol.speech_text('finish init pose')
    
    while rclpy.ok():
        points = partol.get_target_points()
        for point in points:
            x,y,yaw=point[0],point[1],point[2]
            target_pose = partol.get_pose_by_xyyaw(x,y,yaw)
            partol.speech_text(f'go to pose: {x},{y}')
            partol.nav_to_pose(target_pose)
            partol.speech_text(f'FF')
            partol.record_img()
            partol.speech_text(f'record img: {x},{y}')

    partol.destroy_node()
    rclpy.shutdown()
            



