// Engineering AI Assistant scalar signal-flow engine. No dynamic/native user code loading.
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

using Vec=std::vector<double>;
using std::size_t;

double checked(double x){if(!std::isfinite(x)) throw std::runtime_error("Non-finite arithmetic result (check limits, units and step size)");return x;}
struct Expr{
 std::string op; double constant{}; size_t index{}; std::vector<Expr> args;
 double eval(const Vec& v) const{
   if(op=="#") return constant;
   if(op=="v") return v.at(index);
   auto a=[&](size_t i){return args.at(i).eval(v);};
   if(op=="ifelse") return a(0)!=0?a(1):a(2);
   if(op=="and") return a(0)!=0 && a(1)!=0;
   if(op=="or") return a(0)!=0 || a(1)!=0;
   double x=a(0);
   if(op=="neg") return -x;
   if(op=="pos") return x;
   if(op=="not") return x==0;
   if(op=="sin") return std::sin(x);
   if(op=="cos") return std::cos(x);
   if(op=="tan") return checked(std::tan(x));
   if(op=="sqrt") return checked(std::sqrt(x));
   if(op=="abs") return std::abs(x);
   if(op=="exp") return checked(std::exp(x));
   if(op=="log") return checked(std::log(x));
   if(op=="log10") return checked(std::log10(x));
   if(op=="tanh") return std::tanh(x);
   if(op=="asin") return checked(std::asin(x));
   if(op=="acos") return checked(std::acos(x));
   if(op=="atan") return std::atan(x);
   if(op=="floor") return std::floor(x);
   if(op=="ceil") return std::ceil(x);
   if(op=="sigmoid") return x>=0?1/(1+std::exp(-x)):std::exp(x)/(1+std::exp(x));
   double y=a(1);
   if(op=="add") return checked(x+y);
   if(op=="sub") return checked(x-y);
   if(op=="mul") return checked(x*y);
   if(op=="div") {if(y==0)throw std::runtime_error("Division by zero");return checked(x/y);}
   if(op=="pow") return checked(std::pow(x,y));
   if(op=="mod"){if(y==0)throw std::runtime_error("Modulo by zero");return checked(x-y*std::floor(x/y));}
   if(op=="lt") return x<y;
   if(op=="le") return x<=y;
   if(op=="gt") return x>y;
   if(op=="ge") return x>=y;
   if(op=="eq") return x==y;
   if(op=="ne") return x!=y;
   if(op=="min") return std::min(x,y);
   if(op=="max") return std::max(x,y);
   if(op=="atan2") return std::atan2(x,y);
   if(op=="clamp"){double z=a(2); if(y>z)throw std::runtime_error("Invalid clamp limits");return std::clamp(x,y,z);}
   throw std::runtime_error("Invalid operator "+op);
 }
};
const std::unordered_map<std::string,int> arity={
 {"add",2},{"sub",2},{"mul",2},{"div",2},{"pow",2},{"mod",2},
 {"lt",2},{"le",2},{"gt",2},{"ge",2},{"eq",2},{"ne",2},{"and",2},{"or",2},
 {"neg",1},{"pos",1},{"not",1},{"sin",1},{"cos",1},{"tan",1},{"sqrt",1},{"abs",1},
 {"exp",1},{"log",1},{"log10",1},{"tanh",1},{"asin",1},{"acos",1},{"atan",1},
 {"floor",1},{"ceil",1},{"sigmoid",1},{"min",2},{"max",2},{"atan2",2},{"ifelse",3},{"clamp",3}};
Expr parse(const std::vector<std::string>& tokens,size_t& p,size_t vars,int depth=0){
 if(depth>512||p>=tokens.size()) throw std::runtime_error("Invalid/overly nested expression");
 std::string op=tokens[p++]; Expr e;
 if(op.empty())throw std::runtime_error("Empty token");
 if(op[0]=='#'){e.op="#";e.constant=checked(std::stod(op.substr(1)));return e;}
 if(op[0]=='v'&&op.size()>1){e.op="v";e.index=std::stoul(op.substr(1));if(e.index>=vars)throw std::runtime_error("Invalid expression variable");return e;}
 e.op=op; auto it=arity.find(op);if(it==arity.end())throw std::runtime_error("Unknown expression operator");
 for(int k=0;k<it->second;k++) e.args.push_back(parse(tokens,p,vars,depth+1));
 return e;
}
Expr read_expr(std::istream& f,size_t vars){
 size_t n; if(!(f>>n)||n<1||n>80000)throw std::runtime_error("Invalid expression count");
 std::vector<std::string> tokens(n);for(auto& t:tokens)if(!(f>>t))throw std::runtime_error("Incomplete expression");
 size_t p=0;auto e=parse(tokens,p,vars);if(p!=n)throw std::runtime_error("Trailing expression tokens");return e;
}
struct Block{
 std::string id; size_t ni,np,ns,no,offset{}; int direct; double sample,next{};
 Vec params,initial,pending; std::vector<int> discrete; std::vector<std::pair<size_t,size_t>> links;
 std::vector<Expr> out,deriv,update;
};
struct Engine{
 std::vector<Block> blocks; std::vector<size_t> order; std::vector<Vec> values; Vec state,events;
 std::string solver; double start,stop,h,sample,minh,maxh,rtol,atol;
 size_t maxsteps,accepted=0,rejected=0,event_index=0;double max_error=0;
 Vec variables(const Block& b,double t,const Vec& x,bool inputs=true){
   Vec v;v.reserve(1+b.ni+b.np+b.ns);v.push_back(t);
   for(auto [a,p]:b.links)v.push_back(inputs?values.at(a).at(p):0);
   v.insert(v.end(),b.params.begin(),b.params.end());
   v.insert(v.end(),x.begin()+b.offset,x.begin()+b.offset+b.ns);return v;
 }
 void eval(double t,const Vec& x){
   for(auto i:order){auto& b=blocks.at(i);auto vars=variables(b,t,x,b.direct);
     try{for(size_t j=0;j<b.no;j++)values[i][j]=checked(b.out[j].eval(vars));}
     catch(const std::exception& e){throw std::runtime_error(b.id+" output: "+e.what());}}
 }
 Vec rhs(double t,const Vec& x){
   eval(t,x);Vec d(x.size(),0);
   for(auto& b:blocks){if(!b.ns)continue;auto vars=variables(b,t,x);
     try{for(size_t j=0;j<b.ns;j++)if(!b.discrete[j])d[b.offset+j]=checked(b.deriv[j].eval(vars));}
     catch(const std::exception& e){throw std::runtime_error(b.id+" derivative: "+e.what());}}
   return d;
 }
 Vec add(const Vec& x,double dt,const std::vector<std::pair<const Vec*,double>>& terms){
   Vec y=x;
   for(size_t i=0;i<y.size();i++){double v=0;for(const auto& [a,c]:terms)v+=c*(*a)[i];y[i]=checked(y[i]+dt*v);}
   return y;
 }
 Vec fixed(double t,const Vec& x,double dt,double end_eval){
   auto k1=rhs(t,x);
   if(solver=="euler")return add(x,dt,{{&k1,1}});
   auto k2=rhs(t+dt/2,add(x,dt,{{&k1,.5}}));
   auto k3=rhs(t+dt/2,add(x,dt,{{&k2,.5}}));
   auto k4=rhs(end_eval,add(x,dt,{{&k3,1}}));
   return add(x,dt,{{&k1,1./6},{&k2,1./3},{&k3,1./3},{&k4,1./6}});
 }
 std::pair<Vec,double> adaptive(double t,const Vec& x,double dt,double end_eval){
   // Dormand–Prince 5(4), absolute + relative weighted infinity norm.
   auto k1=rhs(t,x);
   auto k2=rhs(t+dt/5,add(x,dt,{{&k1,1./5}}));
   auto k3=rhs(t+3*dt/10,add(x,dt,{{&k1,3./40},{&k2,9./40}}));
   auto k4=rhs(t+4*dt/5,add(x,dt,{{&k1,44./45},{&k2,-56./15},{&k3,32./9}}));
   auto k5=rhs(t+8*dt/9,add(x,dt,{{&k1,19372./6561},{&k2,-25360./2187},{&k3,64448./6561},{&k4,-212./729}}));
   auto k6=rhs(end_eval,add(x,dt,{{&k1,9017./3168},{&k2,-355./33},{&k3,46732./5247},{&k4,49./176},{&k5,-5103./18656}}));
   Vec y=add(x,dt,{{&k1,35./384},{&k3,500./1113},{&k4,125./192},{&k5,-2187./6784},{&k6,11./84}});
   auto k7=rhs(end_eval,y);
   Vec z=add(x,dt,{{&k1,5179./57600},{&k3,7571./16695},{&k4,393./640},{&k5,-92097./339200},{&k6,187./2100},{&k7,1./40}});
   double error=0;for(size_t i=0;i<x.size();i++)error=std::max(error,std::abs(y[i]-z[i])/(atol+rtol*std::max(std::abs(x[i]),std::abs(y[i]))));
   return {std::move(y),error};
 }
 static bool near(double x,double y){return std::abs(x-y)<=32*std::numeric_limits<double>::epsilon()*std::max({1.,std::abs(x),std::abs(y)});}
 void pending(Block& b,double t){
   auto vars=variables(b,t,state);for(size_t j=0;j<b.ns;j++)if(b.discrete[j])b.pending[j]=checked(b.update[j].eval(vars));
 }
 void discrete_init(double t){
   eval(t,state);
   for(auto& b:blocks)if(b.sample>0){b.next=t+b.sample;if(!(b.next>t))throw std::runtime_error("Discrete sample time too small");b.pending=b.initial;pending(b,t);}
 }
 void discrete_tick(double t){
   std::vector<size_t> ticking;
   for(size_t i=0;i<blocks.size();i++){auto& b=blocks[i];if(b.sample>0&&near(t,b.next)){
     ticking.push_back(i);for(size_t j=0;j<b.ns;j++)if(b.discrete[j])state[b.offset+j]=b.pending[j];
     auto old=b.next;b.next+=b.sample;if(!(b.next>old))throw std::runtime_error("Discrete sample time too small");
   }}
   if(!ticking.empty()){eval(t,state);for(auto i:ticking)pending(blocks[i],t);}
 }
 void read(std::istream& f){
   std::string magic; f>>magic;if(magic!="EAIS1")throw std::runtime_error("Unsupported input");
   if(!(f>>solver>>start>>stop>>h>>sample>>minh>>maxh>>rtol>>atol>>maxsteps))throw std::runtime_error("Invalid simulation configuration");
   if((solver!="euler"&&solver!="rk4"&&solver!="rk45")||!(stop>start)||!(h>0&&sample>0&&minh>0&&maxh>=minh&&rtol>0&&atol>0))throw std::runtime_error("Invalid solver settings");
   size_t n,ne; if(!(f>>n>>ne)||n<1||n>2000||ne>400000)throw std::runtime_error("Invalid graph size");
   events.resize(ne);for(auto& e:events)f>>e;
   order.resize(n);std::vector<bool> seen(n,false);for(auto& i:order){f>>i;if(i>=n||seen[i])throw std::runtime_error("Invalid execution order");seen[i]=true;}
   for(size_t i=0;i<n;i++){
     Block b; if(!(f>>b.id>>b.ni>>b.np>>b.ns>>b.no>>b.direct>>b.sample)||b.ni>256||b.np>256||b.ns>256||b.no<1||b.no>64||b.sample<0)throw std::runtime_error("Invalid block");
     b.offset=state.size();b.params.resize(b.np);for(auto& p:b.params){f>>p;checked(p);}
     b.initial.resize(b.ns);for(auto& p:b.initial){f>>p;state.push_back(checked(p));}
     b.discrete.resize(b.ns);for(auto& d:b.discrete)f>>d;
     b.links.resize(b.ni);for(auto& [a,p]:b.links){f>>a>>p;if(a>=n)throw std::runtime_error("Invalid link");}
     size_t vars=1+b.ni+b.np+b.ns;
     for(size_t j=0;j<b.no;j++)b.out.push_back(read_expr(f,vars));
     for(size_t j=0;j<b.ns;j++)b.deriv.push_back(read_expr(f,vars));
     for(size_t j=0;j<b.ns;j++)b.update.push_back(read_expr(f,vars));
     values.emplace_back(b.no,0);blocks.push_back(std::move(b));
   }
   for(auto& b:blocks)for(auto [a,p]:b.links)if(p>=blocks[a].no)throw std::runtime_error("Invalid source port");
 }
 void simulate(std::ostream& out){
   double t=start,dt0=solver=="rk45"?std::clamp(h,minh,maxh):h;
   discrete_init(t);
   out<<std::setprecision(17);
   auto output=[&]{eval(t,state);out<<t;for(auto& row:values)for(double v:row)out<<','<<v;out<<'\n';if(!out)throw std::runtime_error("Cannot write results");};
   output();
   size_t sample_index=1;
   while(t<stop&&!near(t,stop)){
     double target=std::min(stop,start+sample*static_cast<double>(sample_index));
     if(!(target>t))throw std::runtime_error("Output sample interval below time resolution");
     while(t<target&&!near(t,target)){
       while(event_index<events.size()&&(events[event_index]<t||near(events[event_index],t)))event_index++;
       double boundary=target;bool event=false;
       if(event_index<events.size()&&events[event_index]<=boundary){boundary=events[event_index];event=true;}
       for(auto& b:blocks)if(b.sample>0&&b.next<=boundary){boundary=b.next;event=true;}
       double dt=std::min(solver=="rk45"?dt0:h,boundary-t);
       if(!(dt>0)||!(t+dt>t))throw std::runtime_error("Step underflow");
       if(accepted+rejected>=maxsteps)throw std::runtime_error("Maximum solver steps reached");
       bool at_boundary=near(t+dt,boundary);
       if(at_boundary)dt=boundary-t;
       double end_eval=(at_boundary&&event)?std::nextafter(boundary,t):t+dt;
       if(solver=="rk45"){
         auto [y,error]=adaptive(t,state,dt,end_eval);
         if(!std::isfinite(error))throw std::runtime_error("Nonfinite solver error");
         double factor=error==0?5:std::clamp(.9*std::pow(error,-.2),.2,5.);
         if(error>1){
           rejected++;
           if(dt<=minh||(dt*factor<minh&&dt<=minh*1.01))throw std::runtime_error("Requested tolerance cannot be met at minimum step");
           dt0=std::max(minh,dt*std::min(factor,.9));continue;
         }
         state=std::move(y);max_error=std::max(max_error,error);dt0=std::clamp(dt*factor,minh,maxh);
       }else state=fixed(t,state,dt,end_eval);
       t=at_boundary?boundary:t+dt;accepted++;
       if(at_boundary&&event)discrete_tick(t);
     }
     if(near(t,target))t=target;
     output();sample_index++;
   }
   std::cerr<<"accepted="<<accepted<<" rejected="<<rejected<<" max_scaled_local_error=";if(solver=="rk45")std::cerr<<max_error;else std::cerr<<"not_estimated";std::cerr<<"\n";
 }
};
int main(int argc,char** argv){
 try{
   if(argc!=3)throw std::runtime_error("Usage: eais_engine graph.txt output.csv");
   std::ifstream input(argv[1]);if(!input)throw std::runtime_error("Cannot open graph");
   std::ofstream output(argv[2]);if(!output)throw std::runtime_error("Cannot open result");
   Engine e;e.read(input);e.simulate(output);return 0;
 }catch(const std::exception& e){std::cerr<<"Simulation error: "<<e.what()<<"\n";return 1;}
}
