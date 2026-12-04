#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
int main(int argc, char *argv[]) {
    for (int i = 1; i < argc; i++) @autoreleasepool {
        NSString *path = [NSString stringWithUTF8String:argv[i]];
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"zh-Hans", @"en-US"];
        NSError *error = nil;
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithURL:[NSURL fileURLWithPath:path] options:@{}];
        if (![handler performRequests:@[request] error:&error]) { NSLog(@"%@", error); return 1; }
        NSMutableArray *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *row in request.results) {
            NSString *s = [row topCandidates:1].firstObject.string;
            if (s) [lines addObject:s];
        }
        if (![[lines componentsJoinedByString:@"\n"] writeToFile:[path stringByAppendingString:@".vision"] atomically:YES encoding:NSUTF8StringEncoding error:&error]) return 2;
    }
    return 0;
}
